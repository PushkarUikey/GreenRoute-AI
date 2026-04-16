# GreenRoute AI 🌿 🚚

An Agentic AI logistics dispatcher built with Python and Streamlit. GreenRoute AI acts as an autonomous fleet manager that prioritizes environmental sustainability. Instead of simply finding the fastest route, it calculates live temporal and physical parameters to minimize carbon emissions and reduce engine idling.

## 🌟 Key Features

* **Agentic AI Decision Engine:** Autonomously evaluates multiple route options, applies strict environmental policies, and actively diverts fleets away from heavy traffic to prevent idling emissions.
* **Live Traffic Integration:** Natively powered by the **TomTom Routing API** to calculate real-time congestion and adjust ETA and emission algorithms on the fly.
* **Dynamic Fleet Physics:** Calculates emissions based on customizable fleet parameters (e.g., Heavy Freight vs. Light Commercial). Includes a zero-tailpipe logic branch for Electric Vehicles (EVs) that optimizes for battery range.
* **Live Weather Heuristics:** Integrates with the Open-Meteo API to adjust fuel-burn parameters based on real-time wind and rain resistance.
* **Interactive Data Dashboards:** Uses `pandas` and Streamlit charting to generate side-by-side visual comparisons of Route Emissions vs. Time.
* **Exportable Dispatch Reports:** Generates one-click downloadable `.txt` dispatch manifests for drivers, including the AI's transparent reasoning for route selection.

## 🛠️ Tech Stack

* **Frontend/UI:** Streamlit
* **Mapping/GIS:** Folium, Streamlit-Folium
* **Data Processing:** Pandas, Python `statistics`, `math`
* **External APIs:** TomTom Directions API (Live Traffic), Nominatim (Geocoding), Open-Meteo (Weather)

## 🚀 How to Run Locally

1. **Clone the repository:**
   ```bash
   git clone [https://github.com/YourUsername/GreenRoute-AI.git](https://github.com/YourUsername/GreenRoute-AI.git)
   cd GreenRoute-AI
2. **Install the required dependencies:**
   ```bash
   pip install -r requirements.txt
3. **Run the application:**
   ```bash
   streamlit run app.py
4. **Using the App:**
* Enter a valid TomTom API Key in the sidebar.

* Input your start and destination locations.

* Adjust your fleet weight and vehicle type, and click Run Logistics Agent.

🧠 Why Agentic AI?

Traditional GPS routing models operate on a predictive basis with a single objective function: time. GreenRoute AI operates on an Agentic loop: it perceives its environment (live APIs), evaluates based on a strict environmental policy, takes autonomous action (rejecting standard highways), and provides transparent reasoning for its eco-diversions.