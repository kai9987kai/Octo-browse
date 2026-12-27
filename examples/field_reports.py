"""Synthetic HTML fixtures shared by the comparison demo and live browser checks."""


def article(west: bool) -> str:
    heading, color, label, value, counts = (
        ("West lagoon", "#126968", "TIDE STATION 04", 57, [23, 36, 41, 30, 53, 57])
        if west else ("North inlet", "#474bbb", "TIDE STATION 08", 86, [36, 58, 46, 63, 76, 86])
    )
    bars = "".join(
        f'<div style="height:{n}%;opacity:{0.3 + i * 0.14:.2f}"><b>{n}</b></div>'
        for i, n in enumerate(counts)
    )
    source = "near the salt marsh" if west else "beside the sandbar"
    return f"""<!doctype html><html lang="en"><title>{heading} · Field journal</title><style>
        body {{ margin:0 auto; max-width:660px; color:#1c2b3f; background:#fff; font:16px/1.6 Georgia,serif; }}
        main {{ padding: 32px 8% 75vh; }} header {{ font:600 11px 'Segoe UI'; color:{color};
          letter-spacing:2px; }} h1 {{ margin:10px 0 12px; font: bold 36px Georgia; }}
        h2 {{ font: bold 20px Georgia; }} figure {{ margin:26px 0; background:{color}0c;
          border-radius:14px; padding:20px 20px 12px; font:600 13px 'Segoe UI'; color:{color}; }}
        section {{ display:flex; gap:4%; height:104px; align-items:end;
          margin:26px 0 10px; border-bottom:1px solid {color}55 }}
        section div {{ flex:1; position:relative; background:{color}; border-radius:5px 5px 0 0 }}
        b {{ position:absolute; top:-20px; text-align:center; width:100% }}
        footer {{ display:flex; justify-content:space-between; font-size:12px; font-weight:400; }}
        input {{ border:1px solid #b6b9cc; padding:8px; border-radius:4px }}
        </style><main><article><header>{label} &nbsp; / &nbsp; FIELD JOURNAL</header>
        <h1>{heading}</h1>
        <p>At low tide, the survey team counted {value} sandpipers {source}.
        The birds fed in small groups along the waterline.</p>
        <figure>Sandpipers observed<section>{bars}</section><footer>
        <span>March 1</span><span>March 6</span></footer></figure>
        <h2>Notes from the shore</h2>
        <p>On the last morning of the survey, the wind fell just before sunrise.
        We counted the flock again at high tide, taking care to separate new arrivals from returning birds.</p>
        <input aria-label="Field notes" placeholder="Add field notes">
        <p>At dusk the tide was already turning. The local team marked its route
        across the shallows and packed the scopes away.</p></article></main></html>"""
