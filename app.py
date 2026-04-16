import streamlit as st
import folium
from streamlit_folium import st_folium
import requests
from statistics import mean
import pandas as pd

# ==========================================
# 1. PAGE CONFIGURATION & SESSION STATE
# ==========================================
st.set_page_config(page_title="GreenRoute AI", page_icon="🌿", layout="wide")
st.markdown(
    """
    <style>
        html, body, [class*="css"]  { font-family: "Inter", "Segoe UI", sans-serif; }
        .stApp { background: radial-gradient(circle at 20% 0%, #0b1220 0%, #040814 45%, #020617 100%); color: #e5e7eb; }
        .main .block-container { padding-top: 1rem; padding-bottom: 1.2rem; max-width: 1200px; }
        [data-testid="stSidebar"] { background: linear-gradient(180deg, #0f172a 0%, #111827 100%); border-right: 1px solid rgba(148, 163, 184, 0.2); }
        [data-testid="stSidebar"] * { color: #e2e8f0 !important; }
        .stButton > button {
            border-radius: 10px; border: 1px solid #22c55e; background: linear-gradient(90deg, #16a34a 0%, #22c55e 100%);
            color: #052e16; font-weight: 700; transition: all 0.2s ease-in-out; box-shadow: 0 6px 18px rgba(34, 197, 94, 0.25);
        }
        .stButton > button:hover { transform: translateY(-1px); box-shadow: 0 10px 22px rgba(34, 197, 94, 0.35); }
        .stTextInput > div > div > input { border-radius: 10px; border: 1px solid rgba(148, 163, 184, 0.35); background: rgba(15, 23, 42, 0.7); color: #e5e7eb; }
        [data-testid="stMetric"] { background: rgba(15, 23, 42, 0.75); border: 1px solid rgba(148, 163, 184, 0.25); border-radius: 14px; padding: 10px 14px; }
        [data-testid="stMetricLabel"], [data-testid="stMetricValue"] { color: #e2e8f0; }
        .legend-chip {
            display: inline-block; padding: 5px 11px; border-radius: 999px; margin-right: 8px; margin-bottom: 6px;
            font-size: 0.76rem; font-weight: 700; color: #e5e7eb; box-shadow: inset 0 0 0 1px rgba(255, 255, 255, 0.08);
        }
    </style>
    """,
    unsafe_allow_html=True,
)

# Memory state
if "agent_has_run" not in st.session_state: st.session_state.agent_has_run = False
if "ai_decision" not in st.session_state: st.session_state.ai_decision = None
if "map_center" not in st.session_state: st.session_state.map_center = [19.0760, 72.8777]
if "resolved_start" not in st.session_state: st.session_state.resolved_start = ""
if "resolved_end" not in st.session_state: st.session_state.resolved_end = ""
if "agent_notice" not in st.session_state: st.session_state.agent_notice = ""
if "api_error" not in st.session_state: st.session_state.api_error = ""


# ==========================================
# 2. REAL APIs: GEOCODING AND TOMTOM ROUTING
# ==========================================
def get_coordinates(city_name):
    """Geocodes text to GPS using Free Nominatim API."""
    url = f"https://nominatim.openstreetmap.org/search?q={city_name}&format=json&limit=1"
    try:
        response = requests.get(url, headers={'User-Agent': 'GreenRouteApp/1.0'}, timeout=10)
        if response.status_code == 200 and len(response.json()) > 0:
            data = response.json()[0]
            return float(data['lat']), float(data['lon']), data['display_name']
    except requests.RequestException:
        st.session_state.api_error = "Geocoding service unreachable. Please check internet."
    return None


def fetch_tomtom_routes(start_coords, end_coords, api_key):
    """Fetches real driving routes WITH LIVE TRAFFIC from TomTom."""
    locations = f"{start_coords[0]},{start_coords[1]}:{end_coords[0]},{end_coords[1]}"
    url = f"https://api.tomtom.com/routing/1/calculateRoute/{locations}/json"
    params = {
        "key": api_key,
        "maxAlternatives": 2,  # Ask TomTom for up to 2 alternative bypasses
        "traffic": "true",  # LIVE TRAFFIC ENABLED
    }

    try:
        response = requests.get(url, params=params, timeout=12)
        data = response.json()

        if "routes" not in data:
            st.session_state.api_error = "TomTom API Error. Please check your API Key."
            return []

        fmt_routes = []
        for i, r in enumerate(data["routes"]):
            dist_km = r["summary"]["lengthInMeters"] / 1000.0
            dur_mins = r["summary"]["travelTimeInSeconds"] / 60.0
            coords = [(pt["latitude"], pt["longitude"]) for pt in r["legs"][0]["points"]]

            fmt_routes.append({
                "id": i,
                "distance_km": dist_km,
                "duration_mins": dur_mins,
                "coords": coords
            })

        if len(fmt_routes) == 1:
            st.session_state.agent_notice = "TomTom found exactly 1 physical road. No alternatives available."
        else:
            st.session_state.agent_notice = f"TomTom found {len(fmt_routes)} distinct drivable routes with live traffic data."

        return fmt_routes
    except requests.RequestException:
        st.session_state.api_error = "TomTom routing service unreachable. Please check internet."
        return []


# ==========================================
# 3. AGENTIC AI LOGIC
# ==========================================
def get_weather_penalty(lat, lon):
    try:
        data = requests.get(
            f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}&current=weather_code,precipitation,wind_speed_10m",
            timeout=5).json().get("current", {})
        rain, wind = float(data.get("precipitation", 0) or 0), float(data.get("wind_speed_10m", 0) or 0)
        p, n = 1.0, "Clear or mild weather"
        if rain > 2: p += 0.07; n = "Moderate rain"
        if rain > 8: p += 0.08; n = "Heavy rain"
        if wind > 25: p += 0.05; n = "Strong wind"
        return p, n
    except:
        return 1.0, "Weather unavailable"


def dynamic_ai_agent(routes, weather_pen, weather_note, v_type, c_weight):
    if v_type == "Electric Vehicle (EV)":
        b_g, i_g, w_p = 0, 0, 0
    elif v_type == "Heavy Freight (Diesel)":
        b_g, i_g, w_p = 700, 45, 15
    else:
        b_g, i_g, w_p = 130, 12, 5

    for r in routes:
        exp_mins = (r["distance_km"] / 42) * 60
        c_ratio = r["duration_mins"] / max(exp_mins, 1)
        r["congestion_ratio"] = c_ratio
        if v_type == "Electric Vehicle (EV)":
            r["estimated_co2"] = 0.0
        else:
            avg_s = r["distance_km"] / max(r["duration_mins"] / 60, 0.1)
            sg_factor = 1 + max(0, (35 - avg_s) / 100)
            r["estimated_co2"] = (r["distance_km"] * (b_g + (c_weight * w_p)) * sg_factor * weather_pen) + (
                        r["duration_mins"] * i_g * (1 + max(0, c_ratio - 1)))

    standard_route = routes[0]  # Route 0 is always TomTom's default
    best_route = min(routes,
                     key=lambda x: x["duration_mins"] if v_type == "Electric Vehicle (EV)" else x["estimated_co2"])

    # EXACT ROLE NAMING
    def get_sort_key(r):
        return 0 if r["id"] == standard_route["id"] else 1 if r["id"] == best_route["id"] else 2

    all_sorted_routes = sorted(routes, key=get_sort_key)

    alt_counter = 1
    for r in all_sorted_routes:
        if r["id"] == best_route["id"]:
            r["role"], r["color"] = "Green Route", "#22c55e"
        elif r["id"] == standard_route["id"]:
            r["role"], r["color"] = "Standard Route (heavy traffic)", "#ef4444"
        else:
            num_alts = len(
                [x for x in all_sorted_routes if x["id"] != best_route["id"] and x["id"] != standard_route["id"]])
            if num_alts > 1:
                r["role"], r["color"] = f"Alternative Route {alt_counter}", "#3b82f6"
                alt_counter += 1
            else:
                r["role"], r["color"] = "Alternative Route", "#3b82f6"

    if len(routes) > 1:
        highest_emission_route = max(routes, key=lambda x: x["estimated_co2"])
        co2_saved = max(0, highest_emission_route["estimated_co2"] - best_route["estimated_co2"])
    else:
        co2_saved = 0.0

    if len(routes) == 1:
        reason = "Only 1 physical route available. No eco-diversion possible."
    elif v_type == "Electric Vehicle (EV)":
        reason = "Electric Vehicle selected. Zero tailpipe emissions. AI prioritized the fastest route to preserve battery."
    elif standard_route["id"] == best_route["id"]:
        reason = f"The standard route is the most eco-friendly choice based on live traffic. Weather: {weather_note}."
    else:
        reason = f"AI diverted to an alternative bypass to prevent heavy idling emissions. Weather: {weather_note}."

    return {"standard_route": standard_route, "best_route": best_route, "all_routes": all_sorted_routes,
            "co2_saved": co2_saved, "reason": reason}


# ==========================================
# 4. WEB UI (SIDEBAR)
# ==========================================
st.sidebar.header("GreenRoute Agent 🌍")

tt_api_key = st.sidebar.text_input("TomTom API Key (Live Traffic)", type="password")
st.sidebar.caption("Powered by TomTom Live Routing")

st.sidebar.markdown("### 🚚 Fleet Parameters")
v_type = st.sidebar.selectbox("Vehicle Type",
                              ["Light Commercial (Petrol/Diesel)", "Heavy Freight (Diesel)", "Electric Vehicle (EV)"])
c_weight = st.sidebar.slider("Cargo Weight (Tons)", 0.0, 40.0, 2.5, 0.5)

st.sidebar.markdown("---")
start_point = st.sidebar.text_input("Start Location", value="")
end_point = st.sidebar.text_input("End Location", value="")

if st.sidebar.button("Run Logistics Agent", type="primary"):
    with st.spinner("Analyzing live TomTom traffic and fleet parameters..."):
        st.session_state.agent_notice = ""
        st.session_state.api_error = ""

        if not tt_api_key:
            st.sidebar.error("❌ Please enter your TomTom API Key.")
            st.stop()
        if not start_point.strip() or not end_point.strip():
            st.sidebar.error("Please enter both locations.")
            st.stop()

        start_data, end_data = get_coordinates(start_point), get_coordinates(end_point)
        if st.session_state.api_error:
            st.sidebar.error(st.session_state.api_error)
        elif start_data and end_data:
            start_coords, end_coords = (start_data[0], start_data[1]), (end_data[0], end_data[1])
            st.session_state.resolved_start, st.session_state.resolved_end = start_data[2], end_data[2]

            live_routes = fetch_tomtom_routes(start_coords, end_coords, tt_api_key)
            if live_routes:
                mp = ((start_coords[0] + end_coords[0]) / 2, (start_coords[1] + end_coords[1]) / 2)
                wp, wn = get_weather_penalty(mp[0], mp[1])
                st.session_state.ai_decision = dynamic_ai_agent(live_routes, wp, wn, v_type, c_weight)
                st.session_state.map_center = start_coords
                st.session_state.vehicle_used, st.session_state.cargo_used = v_type, c_weight
                st.session_state.agent_has_run = True
            else:
                st.sidebar.error("No drivable routes found by TomTom.")
        else:
            st.sidebar.error("Location not found.")

# ==========================================
# 5. DASHBOARD AND MAP RENDERER
# ==========================================
st.title("Route Comparison Dashboard")
m = folium.Map(location=st.session_state.map_center, zoom_start=11, width="100%", height=520)

if st.session_state.agent_has_run:
    decision = st.session_state.ai_decision
    all_routes = decision["all_routes"]

    st.info(f"📍 **Mapped:** {st.session_state.resolved_start} **➔** {st.session_state.resolved_end}")
    if st.session_state.agent_notice: st.warning(st.session_state.agent_notice)

    # 1. UI METRIC CARDS
    cols = st.columns(len(all_routes) + 1)
    for i, route in enumerate(all_routes):
        with cols[i]:
            if "Green Route" in route["role"]:
                st.success(
                    f"🟢 **{route['role']}**\n\nDistance: {route['distance_km']:.1f} km\n\nETA: {route['duration_mins']:.0f} min\n\nEmissions: {route['estimated_co2'] / 1000:.2f} kg CO₂")
            elif "Standard" in route["role"]:
                st.error(
                    f"🔴 **{route['role']}**\n\nDistance: {route['distance_km']:.1f} km\n\nETA: {route['duration_mins']:.0f} min\n\nEmissions: {route['estimated_co2'] / 1000:.2f} kg CO₂")
            else:
                st.info(
                    f"🔵 **{route['role']}**\n\nDistance: {route['distance_km']:.1f} km\n\nETA: {route['duration_mins']:.0f} min\n\nEmissions: {route['estimated_co2'] / 1000:.2f} kg CO₂")

    with cols[-1]:
        delta_text = "vs highest route" if len(all_routes) > 1 else "No alternatives"
        st.metric(label="Total CO₂ Prevented", value=f"{decision['co2_saved'] / 1000:.2f} kg", delta=delta_text)
        st.caption(decision["reason"])

        st.markdown(
            """
            <span class="legend-chip" style="background:#14532d;border:1px solid #22c55e;">Green Route</span>
            <span class="legend-chip" style="background:#4c0519;border:1px solid #ef4444;">Standard Route (heavy traffic)</span>
            <span class="legend-chip" style="background:#172554;border:1px solid #3b82f6;">Alternative Route</span>
            """, unsafe_allow_html=True
        )


    # 2. DRAW LINES ON MAP
    def map_draw_order(r):
        return 2 if "Green Route" in r["role"] else 0 if "Standard" in r["role"] else 1


    for route in sorted(all_routes, key=map_draw_order):
        weight = 7 if "Green Route" in route["role"] else 10 if "Standard" in route["role"] else 5
        opacity = 1.0 if route["role"] in ["Green Route", "Standard Route (heavy traffic)"] else 0.7
        folium.PolyLine(locations=route["coords"], color=route["color"], weight=weight, opacity=opacity,
                        tooltip=f"{route['role']} | CO₂: {route['estimated_co2'] / 1000:.2f} kg").add_to(m)

    best = decision["best_route"]
    folium.Marker(best["coords"][0], popup="Start", icon=folium.Icon(color="blue")).add_to(m)
    folium.Marker(best["coords"][-1], popup="Destination", icon=folium.Icon(color="black")).add_to(m)
    st_folium(m, height=520, use_container_width=True)

    # 3. INTERACTIVE CHARTS
    st.markdown("---")
    st.subheader("📊 Route Analysis: Emissions vs. Time")

    chart_data = [
        {"Route": r["role"], "Emissions (kg CO₂)": r["estimated_co2"] / 1000, "ETA (mins)": r["duration_mins"]} for r in
        all_routes]
    df = pd.DataFrame(chart_data).set_index("Route")

    chart_col1, chart_col2 = st.columns(2)
    with chart_col1:
        st.markdown("**Total CO₂ Emissions (kg)**"); st.bar_chart(df[["Emissions (kg CO₂)"]])
    with chart_col2:
        st.markdown("**Estimated Time of Arrival (mins)**"); st.bar_chart(df[["ETA (mins)"]])

    # 4. EXPORT REPORT
    st.markdown("---")
    report_text = f"""GREENROUTE AI - OFFICIAL DISPATCH REPORT
--------------------------------------------------
START: {st.session_state.resolved_start}
DESTINATION: {st.session_state.resolved_end}
FLEET: {st.session_state.vehicle_used} | {st.session_state.cargo_used} Tons

RECOMMENDED ROUTE: {best['role']}
Distance: {best['distance_km']:.1f} km | ETA: {best['duration_mins']:.0f} mins
Emissions: {best['estimated_co2'] / 1000:.2f} kg CO2
Total CO2 Prevented: {decision['co2_saved'] / 1000:.2f} kg

AI REASONING:
{decision['reason']}
--------------------------------------------------
"""
    st.download_button(label="📄 Download Logistics Dispatch Report", data=report_text,
                       file_name="GreenRoute_Dispatch_Report.txt", mime="text/plain")

else:
    st.info(
        "👋 **Welcome to GreenRoute AI!** Enter a Start and End location in the sidebar to calculate the most eco-friendly route.")
    st_folium(m, height=520, use_container_width=True)