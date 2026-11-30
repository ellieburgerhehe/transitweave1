import os
import math
import folium
import osmnx as ox
import networkx as nx

from shapely.geometry import Polygon, LineString
from scipy.spatial import cKDTree

# Find the project folder and set the locations of the saved files
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
GRAPH_FILE = os.path.join(BASE_DIR, "dubai_expanded_walk.graphml")
MAP_FILE = os.path.join(BASE_DIR, "static", "walking_route.html")
GAP_MAP_FILE = os.path.join(BASE_DIR, "static", "missing_links.html")


# DISTANCE CALCULATION
def haversine(lat1, lon1, lat2, lon2):
    """Calculate straight-line distance in metres."""
    radius = 6371000  # Average radius of the Earth in metres

    # Convert latitude and longitude from degrees to radians
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)

    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)

    # Apply the Haversine formula to calculate distance
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(p1) * math.cos(p2)
        * math.sin(dlon / 2) ** 2
    )

    return 2 * radius * math.asin(math.sqrt(a))


# WALKING NETWORK SETUP
def load_walking_network():
    """Load outdoor pedestrian network and add mapped indoor corridors."""
    # Load the saved OpenStreetMap pedestrian network
    G = ox.load_graphml(GRAPH_FILE)

    print("Saved walking network loaded!")

    try:
        # Add indoor corridors where they are available in OpenStreetMap
        add_indoor_corridors(G)
    except Exception as error:
        print("Indoor data unavailable:", error)

    return G


def add_indoor_corridors(G):
    """
    Add mapped indoor corridor lines from OpenStreetMap.
    Only mapped corridors are included.
    """

    # Find the northern, southern, eastern and western limits of the network
    north = max(data["y"] for _, data in G.nodes(data=True))
    south = min(data["y"] for _, data in G.nodes(data=True))
    east = max(data["x"] for _, data in G.nodes(data=True))
    west = min(data["x"] for _, data in G.nodes(data=True))

    # Create a slightly larger boundary around the network
    polygon = Polygon([
        (west - 0.001, south - 0.001),
        (east + 0.001, south - 0.001),
        (east + 0.001, north + 0.001),
        (west - 0.001, north + 0.001)
    ])

    # Select corridor features from OpenStreetMap
    tags = {
        "highway": ["corridor"],
        "indoor": ["corridor"]
    }

    features = ox.features_from_polygon(polygon, tags)

    indoor_count = 0

    # Go through each mapped indoor corridor
    for osm_id, row in features.iterrows():

        geometry = row.geometry

        # Only process corridors represented by lines
        if not isinstance(geometry, LineString):
            continue

        coordinates = list(geometry.coords)

        if len(coordinates) < 2:
            continue

        indoor_nodes = []

        # Turn each corridor coordinate into a graph node
        for index, (lon, lat) in enumerate(coordinates):

            node_id = f"indoor_{osm_id}_{index}"

            G.add_node(
                node_id,
                x=lon,
                y=lat,
                indoor=True
            )

            indoor_nodes.append(node_id)

        # Connect each corridor point to the next one
        for u, v in zip(indoor_nodes[:-1], indoor_nodes[1:]):

            u_data = G.nodes[u]
            v_data = G.nodes[v]

            # Calculate the distance between consecutive points
            distance = haversine(
                u_data["y"], u_data["x"],
                v_data["y"], v_data["x"]
            )

            # Add connections in both directions
            G.add_edge(
                u, v,
                length=distance,
                indoor=True
            )

            G.add_edge(
                v, u,
                length=distance,
                indoor=True
            )

        indoor_count += 1

    # Find the original outdoor nodes before connecting indoor corridors
    original_nodes = [
        node for node, data in G.nodes(data=True)
        if not data.get("indoor", False)
    ]

    original_coords = [
        (G.nodes[node]["y"], G.nodes[node]["x"])
        for node in original_nodes
    ]

    # Check indoor corridor endpoints for nearby outdoor paths
    for node, data in list(G.nodes(data=True)):

        if not data.get("indoor", False):
            continue

        # Only connect the endpoints of indoor corridors
        indoor_neighbours = list(G.neighbors(node))

        if len(indoor_neighbours) != 1:
            continue

        # Find the closest outdoor node
        nearest = min(
            original_nodes,
            key=lambda other: haversine(
                data["y"], data["x"],
                G.nodes[other]["y"], G.nodes[other]["x"]
            )
        )

        # Calculate the distance to that outdoor node
        distance = haversine(
            data["y"], data["x"],
            G.nodes[nearest]["y"],
            G.nodes[nearest]["x"]
        )

        # Connect the corridor only if the outdoor path is within 35 metres
        if distance <= 35:

            G.add_edge(
                node, nearest,
                length=distance,
                indoor_connector=True
            )

            G.add_edge(
                nearest, node,
                length=distance,
                indoor_connector=True
            )

    print("Indoor corridor features added:", indoor_count)


# LOCATION SEARCH
def geocode_location(location):
    """Convert a Dubai location into coordinates using fallback queries."""

    location = location.strip()

    # Try different search formats if the first location search fails
    queries = [
        f"{location}, Dubai, UAE",
        f"{location}, Dubai, United Arab Emirates",
        f"{location.replace(' Metro Station', '')}, Business Bay, Dubai, UAE",
        f"{location.replace(' Metro Station', '')}, Dubai, UAE"
    ]

    for query in queries:
        try:
            # Use OSMnx to find the location's coordinates
            result = ox.geocode(query)
            if result:
                print("Geocoded:", query)
                return result
        except Exception as error:
            print("Geocoding attempt failed:", query)

    # Tell the user if the location could not be found
    raise ValueError(
        f"Could not find '{location}'. Try a nearby landmark or area name."
    )


# FINDING THE NEAREST WALKING PATH
def find_nearest_node(G, latitude, longitude):
    """Find the nearest node in the largest connected walking network."""

    # Check that the pedestrian network contains nodes
    if len(G.nodes) == 0:
        raise ValueError("The walking network is empty.")

    # Create an undirected copy to check network connections
    undirected = nx.Graph(G)

    # Find groups of nodes that are connected to each other
    components = list(nx.connected_components(undirected))

    if not components:
        raise ValueError("No connected walking network was found.")

    # Use the largest connected group of walking paths
    main_component = max(components, key=len)

    # Find the closest node to the user's coordinates
    nearest_node = min(
        main_component,
        key=lambda node: haversine(
            latitude,
            longitude,
            G.nodes[node]["y"],
            G.nodes[node]["x"]
        )
    )

    # Calculate the distance from the location to the selected node
    distance = haversine(
        latitude,
        longitude,
        G.nodes[nearest_node]["y"],
        G.nodes[nearest_node]["x"]
    )

    # Reject locations that are too far from the mapped network
    if distance > 250:
        raise ValueError(
            f"This location is outside the mapped walking network. "
            f"The nearest connected path is {round(distance)} metres away."
        )

    return nearest_node


# JOURNEY CONNECTOR
def find_alternative_routes(G, start_node, end_node, number_of_routes=3):
    """Find alternative pedestrian routes."""

    # Create a directed graph to simplify the route calculations
    simple_graph = nx.DiGraph()

    simple_graph.add_nodes_from(G.nodes(data=True))

    # Add connections while keeping the shortest edge between each pair
    for u, v, data in G.edges(data=True):

        distance = float(data.get("length", 0))

        if (
            not simple_graph.has_edge(u, v)
            or distance < simple_graph[u][v]["length"]
        ):
            simple_graph.add_edge(u, v, length=distance)

    routes = []

    try:
        # Generate routes ordered by their total distance
        generator = nx.shortest_simple_paths(
            simple_graph,
            start_node,
            end_node,
            weight="length"
        )

        # Collect the requested number of alternative routes
        for route in generator:
            routes.append(route)

            if len(routes) >= number_of_routes:
                break

    # Return an empty list if no route exists
    except (nx.NetworkXNoPath, nx.NodeNotFound):
        return []

    return routes


def calculate_route_distance(G, route):
    """Calculate total route distance in metres."""

    total = 0

    # Go through each pair of connected nodes in the route
    for u, v in zip(route[:-1], route[1:]):

        edge_data = G.get_edge_data(u, v)

        if not edge_data:
            continue

        # Use the shortest connection between the two nodes
        shortest = min(
            edge_data.values(),
            key=lambda edge: float(edge.get("length", 0))
        )

        # Add its distance to the total
        total += float(shortest.get("length", 0))

    return total


def calculate_walking_time(distance):
    """Estimate walking time at 80 metres per minute."""
    # Estimate time using an assumed walking speed of 80 metres per minute
    return max(1, round(distance / 80))


def create_route_map(G, routes):
    """Create an interactive route map."""

    if not routes:
        raise ValueError("No routes to display.")

    # Use the first route to set the map's starting position
    first = routes[0]

    route_map = folium.Map(
        location=[
            G.nodes[first[0]]["y"],
            G.nodes[first[0]]["x"]
        ],
        zoom_start=16
    )

    # Give each alternative route a different colour
    colours = ["blue", "purple", "orange"]
    all_coordinates = []

    # Draw each route on the map
    for index, route in enumerate(routes):

        coordinates = [
            (G.nodes[node]["y"], G.nodes[node]["x"])
            for node in route
        ]

        all_coordinates.extend(coordinates)

        folium.PolyLine(
            coordinates,
            color=colours[index % len(colours)],
            weight=6,
            opacity=0.85,
            tooltip=f"Route {index + 1}"
        ).add_to(route_map)

    # Mark the starting point in green
    folium.Marker(
        all_coordinates[0],
        tooltip="Start",
        icon=folium.Icon(color="green")
    ).add_to(route_map)

    # Mark the destination in red
    folium.Marker(
        all_coordinates[-1],
        tooltip="Destination",
        icon=folium.Icon(color="red")
    ).add_to(route_map)

    # Adjust the map so all routes are visible
    route_map.fit_bounds(all_coordinates)

    # Save the map as an HTML file
    route_map.save(MAP_FILE)

    return MAP_FILE


# LAST-MILE SCANNER
def scan_last_mile(location, radius):
    """Measure mapped pedestrian network around a transport location."""

    # Find the coordinates of the selected transport location
    latitude, longitude = geocode_location(location)

    nearby_nodes = set()

    # Collect all walking nodes within the selected radius
    for node, data in walking_network.nodes(data=True):
        distance = haversine(
            latitude, longitude,
            data["y"], data["x"]
        )

        if distance <= radius:
            nearby_nodes.add(node)

    # Create a local undirected network to avoid counting
    # the same two-way pedestrian connection twice.
    nearby_graph = walking_network.subgraph(
        nearby_nodes
    ).to_undirected()

    # Count the nearby nodes and connections
    node_count = len(nearby_nodes)
    nearby_edges = nearby_graph.number_of_edges()

    # Calculate the total length of the mapped paths
    total_length = sum(
        float(data.get("length", 0))
        for _, _, data in nearby_graph.edges(data=True)
    )

    # Calculate the area covered by the selected radius
    area_km2 = math.pi * (radius / 1000) ** 2

    # Calculate the length of mapped paths per square kilometre
    path_density = (
        (total_length / 1000) / area_km2
        if area_km2 > 0 else 0
    )

    # Find how much of the local network belongs to its largest connected group
    simple_graph = nx.Graph(nearby_graph)

    if node_count > 0:
        components = list(nx.connected_components(simple_graph))

        largest_component = max(
            (len(component) for component in components),
            default=0
        )

        connectivity = largest_component / node_count
    else:
        connectivity = 0

    # Calculate the prototype score using density and connectivity
    # 70% of the score comes from path density and 30% from connectivity
    density_score = min(path_density / 35, 1) * 70
    connectivity_score = connectivity * 30

    score = round(density_score + connectivity_score)

    # Return the measurements and an explanation of the score
    return {
        "location": location,
        "radius": radius,
        "nodes": node_count,
        "connections": nearby_edges,
        "path_length": round(total_length, 1),
        "path_density": round(path_density, 2),
        "connectivity": round(connectivity * 100, 1),
        "score": score,
        "description": (
            "Prototype indicator based on mapped pedestrian "
            "path density and network connectivity. "
            "It does not verify ramps, shade, crossings, "
            "pavement quality or actual pedestrian accessibility. "
            "Results depend on OpenStreetMap data coverage."
        )
    }


# MISSING LINK DETECTOR
def detect_missing_links(sensitivity):
    """Detect pedestrian gaps and potential transit access gaps."""

    # Set the maximum gap distance for each sensitivity option
    thresholds = {
        "local": 25,
        "neighbourhood": 60,
        "extended": 120,
        "25": 25,
        "50": 50,
        "100": 100,
        "150": 150
    }

    maximum_gap = thresholds.get(str(sensitivity), 60)

    # Check that the pedestrian network has loaded
    if walking_network is None or len(walking_network.nodes) == 0:
        raise ValueError("Walking network is not loaded.")

    # Convert the network into an undirected graph for connectivity checks
    undirected = nx.Graph(walking_network)

    # Separate the network into disconnected groups
    components = [
        list(component)
        for component in nx.connected_components(undirected)
    ]

    # Check the largest groups first
    components.sort(key=len, reverse=True)

    gaps = []

    # Find candidate connections between disconnected groups
    for i in range(len(components)):
        for j in range(i + 1, len(components)):

            # Collect the coordinates of each group
            first_coords = [
                (walking_network.nodes[n]["y"],
                 walking_network.nodes[n]["x"])
                for n in components[i]
            ]

            second_coords = [
                (walking_network.nodes[n]["y"],
                 walking_network.nodes[n]["x"])
                for n in components[j]
            ]

            # Use a KD-tree to quickly find nearby coordinate pairs
            tree = cKDTree(second_coords)
            distances, indices = tree.query(first_coords, k=1)

            # Select the closest pair found
            best = distances.argmin()

            lat1, lon1 = first_coords[best]
            lat2, lon2 = second_coords[indices[best]]

            # Calculate the actual distance using the Haversine formula
            distance = haversine(lat1, lon1, lat2, lon2)

            # Keep only gaps within the selected distance range
            if 20 <= distance <= maximum_gap:
                gaps.append({
                    "distance": round(distance, 1),
                    "start": [lat1, lon1],
                    "end": [lat2, lon2]
                })

    # Remove candidate gaps that are too close to one another
    gaps.sort(key=lambda item: item["distance"])
    filtered_gaps = []

    for gap in gaps:
        start = gap["start"]
        end = gap["end"]
        duplicate = False

        for existing in filtered_gaps:
            old_start = existing["start"]
            old_end = existing["end"]

            # Compare the endpoints to check whether this is a duplicate
            separation = min(
                haversine(start[0], start[1], old_start[0], old_start[1]),
                haversine(start[0], start[1], old_end[0], old_end[1]),
                haversine(end[0], end[1], old_start[0], old_start[1]),
                haversine(end[0], end[1], old_end[0], old_end[1])
            )

            if separation < maximum_gap * 0.5:
                duplicate = True
                break

        if not duplicate:
            filtered_gaps.append(gap)

    # Keep up to ten candidate gaps
    gaps = filtered_gaps[:10]

    # Check how close each metro and bus stop is to a mapped walking path
    transit_gaps = []

    for stop_id, stop in TRANSIT_STOPS.items():

        # Find the closest node in the pedestrian network
        nearest_node = min(
            walking_network.nodes,
            key=lambda node: haversine(
                stop["lat"], stop["lon"],
                walking_network.nodes[node]["y"],
                walking_network.nodes[node]["x"]
            )
        )

        nearest = walking_network.nodes[nearest_node]

        # Calculate the straight-line distance to the nearest path
        distance = haversine(
            stop["lat"], stop["lon"],
            nearest["y"], nearest["x"]
        )

        # Store the stop details and its access status
        transit_gaps.append({
            "stop": stop["name"],
            "type": stop["type"],
            "distance": round(distance, 1),
            "status": (
                "Potential access gap"
                if distance > maximum_gap
                else "Near mapped pedestrian path"
            ),
            "stop_coordinates": [stop["lat"], stop["lon"]],
            "nearest_path": [nearest["y"], nearest["x"]]
        })

    # Create a map to display pedestrian and transit access gaps
    gap_map = folium.Map(
        location=[25.197, 55.275],
        zoom_start=16
    )

    all_points = []

    # Draw the candidate pedestrian gaps as red dashed lines
    for gap in gaps:
        start = gap["start"]
        end = gap["end"]

        all_points.extend([start, end])

        folium.PolyLine(
            [start, end],
            color="red",
            weight=7,
            dash_array="8, 8",
            tooltip=f"Pedestrian gap: {gap['distance']} metres"
        ).add_to(gap_map)

    # Add the metro and bus stops to the map
    for item in transit_gaps:
        stop_location = item["stop_coordinates"]
        path_location = item["nearest_path"]

        all_points.extend([stop_location, path_location])

        is_metro = item["type"] == "metro"

        # Use different marker icons for metro and bus stops
        folium.Marker(
            stop_location,
            tooltip=f"{item['stop']} — {item['distance']}m",
            icon=folium.Icon(
                color="blue" if is_metro else "green",
                icon="train" if is_metro else "bus",
                prefix="fa"
            )
        ).add_to(gap_map)

        # Draw a dashed line when a stop is beyond the selected threshold
        if item["distance"] > maximum_gap:
            folium.PolyLine(
                [stop_location, path_location],
                color="blue" if is_metro else "green",
                weight=5,
                dash_array="5, 8"
            ).add_to(gap_map)

    # Adjust the map to show all the marked locations
    if all_points:
        south = min(p[0] for p in all_points)
        north = max(p[0] for p in all_points)
        west = min(p[1] for p in all_points)
        east = max(p[1] for p in all_points)

        gap_map.fit_bounds([[south, west], [north, east]])

    # Save the map as an HTML file
    gap_map.save(GAP_MAP_FILE)

    # Return the detected gaps, transit information and map location
    return {
        "count": len(gaps),
        "gaps": gaps,
        "threshold": maximum_gap,
        "transit_gaps": transit_gaps,
        "transit_summary": {
            "metro_stops": sum(
                1 for item in transit_gaps
                if item["type"] == "metro"
            ),
            "bus_stops": sum(
                1 for item in transit_gaps
                if item["type"] == "bus"
            ),
            "potential_access_gaps": sum(
                1 for item in transit_gaps
                if item["status"] == "Potential access gap"
            )
        },
        "map": "/static/missing_links.html",
        "note": (
            "Pedestrian gaps are candidate connections between "
            "disconnected mapped network components. Transit distances "
            "are straight-line estimates and require verification."
        )
    }


# MOBILITY EQUITY
def analyse_area(area):
    """Calculate pedestrian network indicators within a 500m radius."""

    # Find the coordinates of the selected area
    latitude, longitude = geocode_location(area)

    radius = 500
    nearby_nodes = set()

    # Collect all pedestrian nodes within 500 metres
    for node, data in walking_network.nodes(data=True):
        distance = haversine(
            latitude, longitude,
            data["y"], data["x"]
        )

        if distance <= radius:
            nearby_nodes.add(node)

    # Create a local undirected network for the selected area
    nearby_graph = walking_network.subgraph(
        nearby_nodes
    ).to_undirected()

    # Count the nodes and connections in the area
    node_count = len(nearby_nodes)
    edge_count = nearby_graph.number_of_edges()

    # Calculate the total length of mapped pedestrian paths
    total_length = sum(
        float(data.get("length", 0))
        for _, _, data in nearby_graph.edges(data=True)
    )

    # Calculate the area covered by the 500-metre radius
    area_km2 = math.pi * (radius / 1000) ** 2

    # Calculate mapped path density per square kilometre
    path_density = (
        (total_length / 1000) / area_km2
        if area_km2 > 0 else 0
    )

    # Convert path density into a score out of 100
    density_score = min(path_density / 35, 1) * 100
    score = round(density_score)

    # Return the measurements for the selected area
    return {
        "area": area,
        "nodes": node_count,
        "connections": edge_count,
        "path_length": round(total_length, 1),
        "path_density": round(path_density, 2),
        "score": score,
        "radius": radius
    }


def compare_areas(area_one, area_two):
    """Compare pedestrian network indicators between two areas."""

    # Analyse each area separately
    first = analyse_area(area_one)
    second = analyse_area(area_two)

    # Calculate the difference between their scores
    difference = abs(first["score"] - second["score"])

    # Return both sets of results and the comparison
    return {
        "area_one": first,
        "area_two": second,
        "difference": difference,
        "indicator": "Mapped pedestrian network density",
        "note": (
            "This is a prototype comparison using the available walking "
            "network. It is not a complete measure of social or transport equity."
        )
    }


# SHARED WALKING NETWORK
# This variable allows different functions to access the same loaded graph
walking_network = None


def set_walking_network(G):
    global walking_network

    # Store the graph loaded by app.py for use in this file
    walking_network = G


# MULTIMODAL JOURNEY PROTOTYPE
# Demonstration metro and bus stops with their approximate coordinates
TRANSIT_STOPS = {
    "business_bay_metro": {
        "name": "Business Bay Metro",
        "type": "metro",
        "lat": 25.1853,
        "lon": 55.2653
    },
    "burj_dubai_metro": {
        "name": "Burj Khalifa / Dubai Mall Metro",
        "type": "metro",
        "lat": 25.1972,
        "lon": 55.2744
    },
    "financial_centre_metro": {
        "name": "Financial Centre Metro",
        "type": "metro",
        "lat": 25.2124,
        "lon": 55.2796
    },
    "bay_square_bus": {
        "name": "Bay Square Bus Stop",
        "type": "bus",
        "lat": 25.1865,
        "lon": 55.2790
    },
    "business_bay_bus": {
        "name": "Business Bay Bus Stop",
        "type": "bus",
        "lat": 25.1880,
        "lon": 55.2670
    },
    "dubai_mall_bus": {
        "name": "Dubai Mall Bus Stop",
        "type": "bus",
        "lat": 25.1990,
        "lon": 55.2780
    }
}


def build_transit_graph():
    """Build a small demonstration metro and bus network."""

    # Create a graph to represent the demonstration transit network
    graph = nx.Graph()

    # Add every metro and bus stop as a node
    for stop_id, stop in TRANSIT_STOPS.items():
        graph.add_node(stop_id, **stop)

    # Approximate Metro travel times in minutes
    metro_connections = [
        ("business_bay_metro", "burj_dubai_metro", 4),
        ("burj_dubai_metro", "financial_centre_metro", 5)
    ]

    # Approximate bus travel times in minutes
    bus_connections = [
        ("business_bay_bus", "bay_square_bus", 5),
        ("bay_square_bus", "dubai_mall_bus", 10),
        ("business_bay_bus", "business_bay_metro", 4),
        ("dubai_mall_bus", "burj_dubai_metro", 4)
    ]

    # Add the metro connections and their estimated travel times
    for start, end, minutes in metro_connections:
        graph.add_edge(
            start, end,
            minutes=minutes,
            mode="Metro",
            route="Demo Metro"
        )

    # Add the bus connections and their estimated travel times
    for start, end, minutes in bus_connections:
        graph.add_edge(
            start, end,
            minutes=minutes,
            mode="Bus",
            route="Demo Bus"
        )

    return graph


def nearest_transit_stop(latitude, longitude):
    """Find the closest stop in the prototype transit network."""

    # Compare the user's coordinates with all demonstration stops
    return min(
        TRANSIT_STOPS,
        key=lambda stop_id: haversine(
            latitude, longitude,
            TRANSIT_STOPS[stop_id]["lat"],
            TRANSIT_STOPS[stop_id]["lon"]
        )
    )


def analyse_multimodal_journey(start, end):
    """Compare walking, metro, bus and combined transit options."""

    # Convert the starting point and destination into coordinates
    start_lat, start_lon = geocode_location(start)
    end_lat, end_lon = geocode_location(end)

    # Build the demonstration metro and bus network
    transit_graph = build_transit_graph()

    # Calculate the straight-line distance between the two locations
    direct_distance = haversine(
        start_lat, start_lon, end_lat, end_lon
    )

    # Increase the distance to estimate a more realistic walking journey
    estimated_walk_distance = direct_distance * 1.35

    # Estimate walking time using 80 metres per minute
    direct_walk_time = max(
        1, round(estimated_walk_distance / 80)
    )

    # Add the direct walking option to the results
    options = [
        {
            "name": "Walking",
            "mode": "Walk",
            "minutes": direct_walk_time,
            "distance": round(estimated_walk_distance),
            "details": (
                "Estimated walking distance. "
                "Not a calculated pedestrian-network route."
            )
        }
    ]

    # Compare metro, bus and combined metro-bus journeys
    categories = {
        "Metro": ["Metro"],
        "Bus": ["Bus"],
        "Metro + Bus": ["Metro", "Bus"]
    }

    for category, allowed_modes in categories.items():

        best_option = None

        # Create a graph containing only the selected transport modes
        mode_graph = nx.Graph()

        mode_graph.add_nodes_from(transit_graph.nodes(data=True))

        for u, v, data in transit_graph.edges(data=True):
            if data["mode"] in allowed_modes:
                mode_graph.add_edge(u, v, **data)

        # Test different pairs of starting and ending transit stops
        for start_stop in TRANSIT_STOPS:
            for end_stop in TRANSIT_STOPS:

                if start_stop == end_stop:
                    continue

                try:
                    # Find the quickest route through the selected transit network
                    path = nx.shortest_path(
                        mode_graph,
                        start_stop,
                        end_stop,
                        weight="minutes"
                    )

                    # Calculate the total transit journey time
                    transit_time = nx.path_weight(
                        mode_graph,
                        path,
                        weight="minutes"
                    )

                    # Identify which transport modes the route uses
                    used_modes = {
                        mode_graph[a][b]["mode"]
                        for a, b in zip(path[:-1], path[1:])
                    }

                    # Only accept combined routes that use both metro and bus
                    if category == "Metro + Bus":
                        if used_modes != {"Metro", "Bus"}:
                            continue

                    first = TRANSIT_STOPS[start_stop]
                    last = TRANSIT_STOPS[end_stop]

                    # Calculate the walking distance to the first stop
                    start_walk = haversine(
                        start_lat, start_lon,
                        first["lat"], first["lon"]
                    )

                    # Calculate the walking distance from the last stop
                    end_walk = haversine(
                        end_lat, end_lon,
                        last["lat"], last["lon"]
                    )

                    # Ignore transit stops more than 1,500 metres away
                    if start_walk > 1500 or end_walk > 1500:
                        continue

                    # Estimate walking time to and from the transit stops
                    access_time = round(start_walk / 80)
                    exit_time = round(end_walk / 80)

                    # Add walking and transit time together
                    total_time = (
                        access_time + transit_time + exit_time
                    )

                    segments = []

                    # Record each part of the transit journey
                    for a, b in zip(path[:-1], path[1:]):
                        edge = mode_graph[a][b]

                        segments.append({
                            "from": TRANSIT_STOPS[a]["name"],
                            "to": TRANSIT_STOPS[b]["name"],
                            "mode": edge["mode"],
                            "minutes": edge["minutes"]
                        })

                    # Store the details of this possible journey
                    candidate = {
                        "name": "Walk + " + category,
                        "mode": category,
                        "minutes": total_time,
                        "distance": round(start_walk + end_walk),
                        "start_walk": round(start_walk),
                        "end_walk": round(end_walk),
                        "transit_minutes": transit_time,
                        "stops": [
                            TRANSIT_STOPS[stop]["name"]
                            for stop in path
                        ],
                        "details": segments
                    }

                    # Keep the quickest option found for this category
                    if (
                        best_option is None
                        or total_time < best_option["minutes"]
                    ):
                        best_option = candidate

                # Skip stop combinations that do not have a valid route
                except (nx.NetworkXNoPath, nx.NodeNotFound):
                    continue

        # Add the best option to the final comparison
        if best_option is not None:
            options.append(best_option)

    # Sort all transport options from quickest to slowest
    options.sort(key=lambda item: item["minutes"])

    # Return the journey comparison and its prototype warning
    return {
        "start": start,
        "end": end,
        "options": options,
        "warning": (
            "Transit results use a small demonstration network and "
            "estimated travel times. They are not official RTA routes, "
            "live schedules, or real-time traffic information."
        )
    }