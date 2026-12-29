/* OCTO-CORTEX ABI 1. Only the SHA-pinned, single-step browser policy is supported. */
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include <math.h>
#include "upstream/pico_runtime.h"
#include "browser_pin.h"

#ifdef _WIN32
#define OC_API __declspec(dllexport)
#else
#define OC_API __attribute__((visibility("default")))
#endif

#define OC_INPUTS 55u
#define OC_HIDDEN 12u
#define OC_OUTPUTS 4u
#define OC_MAX 64u

/* The model and the session use caller-owned fixed storage. No heap or persistent state. */
typedef struct {
    pico_model_t model;
    pico_tensor_t tensors[6];
    pico_model_storage_t storage;
    pico_session_sequence_t single;
    float state[OC_HIDDEN];
    float scratch[64];
    uint8_t digest[32];
} oc_work_t;

OC_API size_t octo_work_bytes_v1(void) {
    return sizeof(oc_work_t);
}

OC_API int octo_pico_v1(const uint8_t *raw, size_t nbytes, const float *features,
                        size_t rows, float *logits) {
    if (!raw || nbytes != OC_PIN_LENGTH || !features || rows == 0 || rows > OC_MAX || !logits) return -1;
    oc_work_t w = {0};
    pico_sha256(raw, nbytes, w.digest);
    if (memcmp(w.digest, OC_PIN, sizeof(w.digest))) return -2;
    for (size_t i = 0; i < rows * OC_INPUTS; ++i) {
        if (!(features[i] >= 0.0f && features[i] <= 1.0f)) return -3;
    }
    w.storage.tensors = w.tensors;
    w.storage.tensor_capacity = sizeof(w.tensors) / sizeof(w.tensors[0]);
    if (pico_load_buffer_static_mode(raw, nbytes, PICO_MODE_ROM, 1, &w.storage, &w.model) != PICO_OK) return -4;
    size_t scratch = sizeof(w.scratch) / sizeof(w.scratch[0]);
    int status = -5;
    if (pico_model_in_dim(&w.model) != OC_INPUTS || pico_model_out_dim(&w.model) != OC_OUTPUTS ||
        pico_model_state_dim(&w.model) != OC_HIDDEN || pico_model_compact_scratch_floats(&w.model) > scratch)
        goto finish;
    w.single.state = w.state;
    w.single.state_dim = OC_HIDDEN;
    w.single.n_steps = 1;
    for (size_t i = 0; i < rows; ++i) {
        memset(w.state, 0, sizeof(w.state));
        w.single.obs = features + i * OC_INPUTS;
        w.single.logits_out = logits + i * OC_OUTPUTS;
        if (pico_model_run_session_batch_compact(&w.model, w.scratch, scratch, &w.single, 1) != PICO_OK)
            goto finish;
        for (size_t j = 0; j < OC_OUTPUTS; ++j)
            if (!isfinite(w.single.logits_out[j])) goto finish;
    }
    status = 0;
finish:
    pico_model_free(&w.model);
    return status;
}
