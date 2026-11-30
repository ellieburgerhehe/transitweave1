
const navigationButtons = document.querySelectorAll("[data-page]");
const pages = document.querySelectorAll(".page");
const topbarTitle = document.querySelector(".topbar p");

const pageTitles = {
    home: "URBAN MOBILITY INTELLIGENCE / DUBAI",
    about: "About TRANSITWEAVE",
    journey: "JOURNEY CONNECTOR / DUBAI",
    lastmile: "LAST-MILE SCANNER / DUBAI",
    missing: "MISSING LINK DETECTOR / DUBAI",
    equity: "MOBILITY EQUITY / DUBAI"
};

function showPage(pageName) {
    pages.forEach(page => page.classList.remove("active"));

    const selectedPage = document.getElementById(pageName);
    if (!selectedPage) return;

    selectedPage.classList.add("active");

    navigationButtons.forEach(button => {
        button.classList.toggle(
            "active",
            button.dataset.page === pageName
        );
    });

    if (topbarTitle) {
        topbarTitle.textContent = pageTitles[pageName] || pageName;
    }

    window.scrollTo(0, 0);
}

navigationButtons.forEach(button => {
    button.addEventListener("click", () => {
        showPage(button.dataset.page);
    });
});


// Helper to send requests to Flask

async function sendRequest(url, data) {

    const response = await fetch(url, {
        method: "POST",
        headers: {
            "Content-Type": "application/json"
        },
        body: JSON.stringify(data)
    });

    const text = await response.text();

    let result;

    try {
        result = JSON.parse(text);
    } catch (error) {
        throw new Error(
            `Server returned an invalid response (${response.status}). Check the Flask route.`
        );
    }

    if (!response.ok) {
        throw new Error(result.error || "Something went wrong.");
    }

    return result;
}

//JOURNEY CONNECTOR

const journeyButton = document.getElementById("analyse-journey");

if (journeyButton) {
    journeyButton.addEventListener("click", async () => {

        const start = document.getElementById("start-location").value.trim();
        const end = document.getElementById("end-location").value.trim();

        const results = document.getElementById("journey-results");
        const map = document.getElementById("journey-map");

        if (!start || !end) {
            results.textContent = "Please enter both locations.";
            return;
        }

        results.innerHTML = "Analysing journey...";

        try {
            const data = await sendRequest("/api/analyse-journey", {
                start: start,
                end: end,
                preference: document.getElementById("route-preference")?.value || "shortest"
            });

            results.innerHTML = `
                <h3>Journey alternatives</h3>
                ${data.routes.map(route => `
                    <div class="module-result-card">
                        <h4>Route ${route.route_number}</h4>
                        <p><strong>${route.distance} metres</strong></p>
                        <p>Estimated walking time: ${route.walking_time} minutes</p>
                        <p>Network points: ${route.locations}</p>
                    </div>
                `).join("")}
                <p class="module-note">${data.message}</p>
            `;

            if (map) {
                map.innerHTML = "";

                const frame = document.createElement("iframe");
                frame.src = "/static/walking_route.html?t=" + Date.now();
                frame.title = "TRANSITWEAVE walking route map";
                frame.style.width = "100%";
                frame.style.height = "500px";
                frame.style.border = "none";

                map.appendChild(frame);
            }

        } catch (error) {
            results.textContent = error.message;
        }
    });
}

// ==========================================
// 1B. MULTIMODAL JOURNEY
// ==========================================

const multimodalButton = document.getElementById("analyse-multimodal");

if (multimodalButton) {
    multimodalButton.addEventListener("click", async () => {

        const output = document.getElementById("multimodal-results");

        const start = document.getElementById("start-location").value.trim();
        const end = document.getElementById("end-location").value.trim();

        if (!start || !end) {
            output.textContent = "Please enter both locations.";
            return;
        }

        output.innerHTML = "Comparing walking and transit options...";

        try {
            const data = await sendRequest(
                "/api/analyse-multimodal",
                {
                    start: start,
                    end: end
                }
            );

            output.innerHTML = `
                <div class="module-result-card">
                    <h3>Multimodal Journey Comparison</h3>

                    ${data.options.map(option => `
                        <div class="route-card">
                            <h3>${option.name}</h3>

                            <h2>${option.minutes} min</h2>

                            <p>Mode: ${option.mode}</p>

                            ${option.distance !== undefined ? `
                                <p>Estimated walking distance:
                                ${option.distance} metres</p>
                            ` : ""}

                            ${option.transit_minutes !== undefined ? `
                                <p>Transit time:
                                ${option.transit_minutes} minutes</p>
                                <p>Walk to transit:
                                ${option.start_walk} metres</p>
                                <p>Walk from transit:
                                ${option.end_walk} metres</p>
                            ` : ""}

                            ${option.stops ? `
                                <h4>Transit stops</h4>
                                <p>${option.stops.join(" → ")}</p>
                            ` : ""}

                            ${option.details && Array.isArray(option.details) ? `
                                <h4>Journey breakdown</h4>
                                ${option.details.map(segment => `
                                    <p>
                                        ${segment.mode}:
                                        ${segment.from} → ${segment.to}
                                        (${segment.minutes} min)
                                    </p>
                                `).join("")}
                            ` : ""}

                        </div>
                    `).join("")}

                    <p class="module-note">${data.warning}</p>
                </div>
            `;

        } catch (error) {
            output.textContent = error.message;
        }
    });
}

//LAST-MILE SCANNER

const scanButton = document.getElementById("scan-accessibility");

if (scanButton) {
    scanButton.addEventListener("click", async () => {

        const output = document.getElementById("accessibility-result");

        output.innerHTML = "Scanning pedestrian network...";

        try {
            const data = await sendRequest("/api/scan-accessibility", {
                location: document.getElementById("scan-location").value,
                distance: document.getElementById("walking-distance").value
            });

            output.innerHTML = `
                <div class="module-result-card">
                    <h3>${data.location}</h3>
                    <h2>${data.score}/100</h2>
                    <p>Mapped network indicator</p>
                    <p>Nearby network nodes: ${data.nodes}</p>
                    <p>Connections: ${data.connections}</p>
                    <p>Mapped path length: ${data.path_length} metres</p>
                    <p>${data.description}</p>
                </div>
            `;

        } catch (error) {
            output.textContent = error.message;
        }
    });
}


//MISSING LINK DETECTOR

const gapButton = document.getElementById("detect-gaps");

if (gapButton) {
    gapButton.addEventListener("click", async () => {
        const output = document.getElementById("gap-result");

        output.innerHTML = "Analysing pedestrian network and transit access...";

        try {
            const data = await sendRequest("/api/detect-gaps", {
                sensitivity: document.getElementById("gap-sensitivity").value
            });

            const transit = data.transit_summary || {};
            const transitGaps = data.transit_gaps || [];

            output.innerHTML = `
                <div class="module-result-card">
                    <h3>${data.count} potential missing links identified</h3>
                    <p>Maximum gap distance: ${data.threshold} metres</p>

                    <h3>Pedestrian Network Gaps</h3>
                    ${data.gaps.map((gap, index) => `
                        <p>Candidate ${index + 1}: ${gap.distance} metres</p>
                    `).join("")}

                    <h3>Transit Access Analysis</h3>
                    <p>Metro stops analysed: ${transit.metro_stops ?? 0}</p>
                    <p>Bus stops analysed: ${transit.bus_stops ?? 0}</p>
                    <p>Potential transit access gaps: ${transit.potential_access_gaps ?? 0}</p>

                    <h3>Transit Stop Details</h3>
                    ${transitGaps.map(stop => `
                        <p>
                            <strong>${stop.stop}</strong> (${stop.type}) —
                            ${stop.distance} metres from nearest mapped path.
                            <br>${stop.status}
                        </p>
                    `).join("")}

                    <p>${data.note}</p>
                </div>
            `;

            const frame = document.createElement("iframe");
            frame.src = data.map + "?t=" + Date.now();
            frame.title = "Pedestrian and transit access analysis map";
            frame.style.width = "100%";
            frame.style.height = "450px";
            frame.style.border = "none";

            output.appendChild(frame);

        } catch (error) {
            output.textContent = error.message;
        }
    });
}



// MOBILITY EQUITY
const equityButton = document.getElementById("compare-equity");

if (equityButton) {
    equityButton.addEventListener("click", async () => {

        const output = document.getElementById("equity-result");

        output.innerHTML = "Comparing pedestrian network indicators...";

        try {
            const data = await sendRequest("/api/compare-equity", {
                area_one: document.getElementById("equity-area-one").value,
                area_two: document.getElementById("equity-area-two").value
            });

            output.innerHTML = `
                <div class="module-result-card">
                    <h3>${data.indicator}</h3>

                    <div class="equity-comparison">
                        <div>
                            <h4>${data.area_one.area}</h4>
                            <h2>${data.area_one.score}/100</h2>
                            <p>${data.area_one.nodes} nodes</p>
                            <p>${data.area_one.connections} connections</p>
                        </div>

                        <div>
                            <h4>${data.area_two.area}</h4>
                            <h2>${data.area_two.score}/100</h2>
                            <p>${data.area_two.nodes} nodes</p>
                            <p>${data.area_two.connections} connections</p>
                        </div>
                    </div>

                    <p>Score difference: ${data.difference} points</p>
                    <p>${data.note}</p>
                </div>
            `;

        } catch (error) {
            output.textContent = error.message;
        }
    });
}
