from flask import Flask, render_template, request, jsonify
# Flask runs the website, render_template loads HTML, request reads browser data, and jsonify sends Python results as JSON.

# Import the functions needed from routing.py
from routing import (
    load_walking_network,
    set_walking_network,
    geocode_location,
    find_nearest_node,
    find_alternative_routes,
    calculate_route_distance,
    calculate_walking_time,
    create_route_map,
    scan_last_mile,
    detect_missing_links,
    analyse_multimodal_journey,
    compare_areas
)

# Create the Flask application
app = Flask(__name__)

# Load the saved pedestrian network and add mapped indoor corridors when available
walking_network = load_walking_network()

# Share the loaded network with the functions in routing.py
set_walking_network(walking_network)

# HOME PAGE
# Opens the main website when someone visits the homepage
@app.route("/")
def home():
    return render_template("index.html")

# JOURNEY CONNECTOR
# Receives the starting point and destination from the website
@app.route("/api/analyse-journey", methods=["POST"])
def analyse_journey():

    # Read the information sent by the browser
    data = request.get_json(silent=True) or {}

    # Get the locations and route preference entered by the user
    start = data.get("start", "").strip()
    end = data.get("end", "").strip()
    preference = data.get("preference", "shortest")

    # Check that both locations have been entered
    if not start or not end:
        return jsonify({"error": "Enter both locations."}), 400

    try:
        # Convert the location names into latitude and longitude
        start_lat, start_lon = geocode_location(start)
        end_lat, end_lon = geocode_location(end)

        # Find the closest points on the pedestrian network
        start_node = find_nearest_node(
            walking_network, start_lat, start_lon
        )

        end_node = find_nearest_node(
            walking_network, end_lat, end_lon
        )

        # Find up to three possible walking routes
        routes = find_alternative_routes(
            walking_network, start_node, end_node, 3
        )

        # Return an error if no connected route is available
        if not routes:
            return jsonify({
                "error": "No connected walking route found. Check graph coverage."
            }), 404

        # Store the results for each route
        results = []

        for route in routes:

            # Calculate the total distance of the route
            distance = calculate_route_distance(
                walking_network, route
            )

            # Save the distance, estimated walking time and number of locations
            results.append({
                "distance": round(distance, 1),
                "walking_time": calculate_walking_time(distance),
                "locations": len(route)
            })

        # Sort the routes by distance for the supported preferences
        if preference in ["fastest", "shortest", "least-walking"]:
            results.sort(key=lambda item: item["distance"])

        # Give each route a number for display on the website
        for index, result in enumerate(results, 1):
            result["route_number"] = index

        # Create a map showing the calculated walking routes
        create_route_map(walking_network, routes)

        # Send the route results back to the website
        return jsonify({
            "routes": results,
            "message": (
                "Walking routes calculated. Indoor corridors are included "
                "only where mapped. Metro and bus are not yet routed."
            )
        })

    # Handle errors caused by invalid location information
    except ValueError as error:
        return jsonify({"error": str(error)}), 400

    # Handle any other unexpected routing errors
    except Exception as error:
        print("JOURNEY ERROR:", error)
        return jsonify({"error": "An unexpected routing error occurred."}), 500

# MULTIMODAL JOURNEY
# Receives the user's locations to compare different transport options
@app.route("/api/analyse-multimodal", methods=["POST"])
def analyse_multimodal():

    # Read the information sent by the browser
    data = request.get_json(silent=True) or {}

    # Get the starting point and destination
    start = data.get("start", "").strip()
    end = data.get("end", "").strip()

    # Check that both locations have been entered
    if not start or not end:
        return jsonify({"error": "Enter both locations."}), 400

    try:
        # Calculate the available walking and public transport combinations
        result = analyse_multimodal_journey(start, end)

        # Send the comparison results back to the website
        return jsonify(result)

    # Handle invalid location or input errors
    except ValueError as error:
        return jsonify({"error": str(error)}), 400

    # Handle unexpected multimodal analysis errors
    except Exception as error:
        print("MULTIMODAL ERROR:", error)
        return jsonify({
            "error": "An unexpected transit analysis error occurred."
        }), 500

# LAST-MILE SCANNER
# Checks the mapped pedestrian network around selected transport stations
@app.route("/api/scan-accessibility", methods=["POST"])
def accessibility_scan():

    # Read the selected location and search distance
    data = request.get_json(silent=True) or {}

    # Connect the website's location options to their full station names
    locations = {
        "business-bay": "Business Bay Metro Station",
        "burj-khalifa": "Burj Khalifa Dubai Mall Metro Station",
        "difc": "Financial Centre Metro Station"
    }

    # Get the user's selected station and distance
    selected = data.get("location")
    distance = int(data.get("distance", 800))

    # Make sure the selected station is valid
    if selected not in locations:
        return jsonify({"error": "Select a valid transport location."}), 400

    try:
        # Analyse the pedestrian network around the selected station
        result = scan_last_mile(locations[selected], distance)

        # Return the analysis results to the website
        return jsonify(result)

    # Handle unexpected scanning errors
    except Exception as error:
        print("LAST MILE ERROR:", error)
        return jsonify({"error": str(error)}), 500

# MISSING LINK DETECTOR
# Finds possible gaps in the mapped pedestrian network
@app.route("/api/detect-gaps", methods=["POST"])
def missing_links():

    # Read the selected gap detection sensitivity
    data = request.get_json(silent=True) or {}

    sensitivity = data.get("sensitivity", "neighbourhood")

    try:
        # Analyse the network and identify potential missing links
        result = detect_missing_links(sensitivity)

        # Send the identified gaps back to the website
        return jsonify(result)

    # Handle unexpected gap detection errors
    except Exception as error:
        print("MISSING LINK ERROR:", error)
        return jsonify({"error": str(error)}), 500

# MOBILITY EQUITY
# Compares the mapped pedestrian networks of two selected areas
@app.route("/api/compare-equity", methods=["POST"])
def mobility_equity():

    # Read the two areas selected by the user
    data = request.get_json(silent=True) or {}

    area_one = data.get("area_one", "").strip()
    area_two = data.get("area_two", "").strip()

    # Check that both areas have been selected
    if not area_one or not area_two:
        return jsonify({"error": "Select both areas."}), 400

    # Make sure the user has selected two different areas
    if area_one == area_two:
        return jsonify({"error": "Choose two different areas."}), 400

    try:
        # Compare the pedestrian network indicators of both areas
        result = compare_areas(area_one, area_two)

        # Return the comparison results to the website
        return jsonify(result)

    # Handle unexpected comparison errors
    except Exception as error:
        print("EQUITY ERROR:", error)
        return jsonify({"error": str(error)}), 500

# Run the Flask application when this file is opened directly
if __name__ == "__main__":
    app.run(debug=True, port=5001)