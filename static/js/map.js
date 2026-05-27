const defaultCenter = [-4.3254, 15.3012];
const map = L.map("map", { zoomControl: false, preferCanvas: true }).setView(defaultCenter, 13);
L.control.zoom({ position: "bottomright" }).addTo(map);

const cameraMarkers = [];
const cameraLayer = L.layerGroup().addTo(map);
const zoneLayer = L.layerGroup().addTo(map);
const routeLayer = L.layerGroup().addTo(map);
const userLayer = L.layerGroup().addTo(map);

let activeBaseLayer = null;
let userMarker = null;
let userAccuracyCircle = null;

const baseLayers = {
  light: L.tileLayer("https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png", {
    maxZoom: 20,
    attribution: "&copy; OpenStreetMap contributors &copy; CARTO",
  }),
  dark: L.tileLayer("https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png", {
    maxZoom: 20,
    attribution: "&copy; OpenStreetMap contributors &copy; CARTO",
  }),
};

const cameraIcon = L.divIcon({
  className: "camera-marker-wrapper",
  html: '<span class="camera-marker-icon" title="Caméra">📷</span>',
  iconSize: [28, 28],
  iconAnchor: [14, 14],
  popupAnchor: [0, -14],
});

const startIcon = L.divIcon({
  className: "map-point-wrapper",
  html: '<span class="map-point-icon start">S</span>',
  iconSize: [26, 26],
  iconAnchor: [13, 13],
});

const endIcon = L.divIcon({
  className: "map-point-wrapper",
  html: '<span class="map-point-icon end">A</span>',
  iconSize: [26, 26],
  iconAnchor: [13, 13],
});

const userIcon = L.divIcon({
  className: "map-user-wrapper",
  html: '<span class="map-user-marker"></span>',
  iconSize: [18, 18],
  iconAnchor: [9, 9],
});

function toNumber(value) {
  const n = Number(value);
  return Number.isFinite(n) ? n : null;
}

function haversineKm(lat1, lng1, lat2, lng2) {
  const toRad = (value) => (value * Math.PI) / 180;
  const r = 6371;
  const dLat = toRad(lat2 - lat1);
  const dLng = toRad(lng2 - lng1);
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLng / 2) ** 2;
  return 2 * r * Math.asin(Math.sqrt(a));
}

function updateMapKpis(cameraCount = 0, zoneCount = 0) {
  const cameras = document.getElementById("map-kpi-cameras");
  const zones = document.getElementById("map-kpi-zones");
  if (cameras) cameras.textContent = String(cameraCount);
  if (zones) zones.textContent = String(zoneCount);
}

function updateTripCard({ status = "", points = 0, distance = 0, lastPassage = "-" } = {}) {
  const statusEl = document.getElementById("map-trip-status");
  const pointsEl = document.getElementById("map-trip-points");
  const distanceEl = document.getElementById("map-trip-distance");
  const lastEl = document.getElementById("map-trip-last");
  if (statusEl) statusEl.textContent = status;
  if (pointsEl) pointsEl.textContent = String(points);
  if (distanceEl) distanceEl.textContent = `${distance.toFixed(2)} km`;
  if (lastEl) lastEl.textContent = lastPassage || "-";
}

function setMapStyle(style) {
  if (activeBaseLayer) {
    map.removeLayer(activeBaseLayer);
  }
  activeBaseLayer = style === "dark" ? baseLayers.dark : baseLayers.light;
  activeBaseLayer.addTo(map);
  document.getElementById("btn-map-style-light")?.classList.toggle("map-style-active", style !== "dark");
  document.getElementById("btn-map-style-dark")?.classList.toggle("map-style-active", style === "dark");
}

function createZonePopup(zone) {
  const commune = zone.commune ? `<br><small>${zone.commune}</small>` : "";
  const description = zone.description ? `<br>${zone.description}` : "";
  return `<strong>${zone.nom || "Zone"}</strong>${commune}${description}`;
}

function safeParseGeoJSON(raw) {
  if (!raw || typeof raw !== "string") return null;
  try {
    return JSON.parse(raw);
  } catch (_) {
    return null;
  }
}

async function loadCameras() {
  cameraLayer.clearLayers();
  cameraMarkers.length = 0;

  const response = await fetch("/api/cameras?active_only=1");
  const data = await response.json();
  const bounds = [];
  for (const camera of data.items || []) {
    const lat = toNumber(camera.latitude);
    const lng = toNumber(camera.longitude);
    if (lat === null || lng === null) continue;
    const marker = L.marker([lat, lng], { icon: cameraIcon }).bindPopup(
      `<strong>${camera.nom}</strong><br>${camera.rue || ""}<br>${camera.commune || ""}`
    );
    marker.addTo(cameraLayer);
    cameraMarkers.push(marker);
    bounds.push([lat, lng]);
  }
  return { bounds, count: cameraMarkers.length };
}

async function loadZones() {
  zoneLayer.clearLayers();
  const response = await fetch("/api/zones?active_only=1");
  const data = await response.json();
  const bounds = [];
  let count = 0;

  for (const zone of data.items || []) {
    const popupHtml = createZonePopup(zone);
    const geo = safeParseGeoJSON(zone.perimetre_geojson);
    if (geo) {
      const geoLayer = L.geoJSON(geo, {
        style: {
          color: "#22c55e",
          weight: 2,
          opacity: 0.9,
          fillColor: "#86efac",
          fillOpacity: 0.15,
        },
      }).bindPopup(popupHtml);
      geoLayer.addTo(zoneLayer);
      try {
        const geoBounds = geoLayer.getBounds();
        if (geoBounds && geoBounds.isValid()) bounds.push(geoBounds);
      } catch (_) {
        // Ignore invalid geometry.
      }
      count += 1;
      continue;
    }

    const lat = toNumber(zone.latitude);
    const lng = toNumber(zone.longitude);
    if (lat === null || lng === null) continue;
    const marker = L.circleMarker([lat, lng], {
      radius: 7,
      color: "#16a34a",
      weight: 2,
      fillColor: "#4ade80",
      fillOpacity: 0.35,
    }).bindPopup(popupHtml);
    marker.addTo(zoneLayer);
    bounds.push([lat, lng]);
    count += 1;
  }
  return { bounds, count };
}

function fitToMapData(cameraBounds, zoneBounds) {
  const points = [...cameraBounds, ...zoneBounds].filter(Boolean);
  if (!points.length) return;

  const group = L.featureGroup();
  for (const item of points) {
    if (Array.isArray(item) && item.length === 2) {
      group.addLayer(L.marker(item));
    } else if (item && typeof item.isValid === "function" && item.isValid()) {
      group.addLayer(L.rectangle(item));
    }
  }
  const bounds = group.getBounds();
  if (bounds && bounds.isValid()) {
    map.fitBounds(bounds, { padding: [40, 40] });
  }
}

function clearRouteLayer() {
  routeLayer.clearLayers();
}

async function loadTrajectory(plaque) {
  const response = await fetch(`/api/trajectory?plaque=${encodeURIComponent(plaque)}`);
  const data = await response.json();
  clearRouteLayer();
  if (!data.items || data.items.length === 0) {
    updateTripCard({ status: "Aucun passage trouvé pour cette plaque.", points: 0, distance: 0, lastPassage: "-" });
    return;
  }

  const sortedItems = [...data.items].sort((a, b) => String(a.date_heure || "").localeCompare(String(b.date_heure || "")));
  const routePoints = [];
  for (const item of sortedItems) {
    const lat = toNumber(item.latitude);
    const lng = toNumber(item.longitude);
    if (lat !== null && lng !== null) {
      routePoints.push([lat, lng]);
    }
  }

  let simulated = false;
  if (!routePoints.length) {
    if (cameraMarkers.length === 0) {
      updateTripCard({
        status: "Coordonnées GPS absentes et caméras indisponibles.",
        points: 0,
        distance: 0,
        lastPassage: sortedItems.at(-1)?.date_heure || "-",
      });
      return;
    }
    simulated = true;
    for (let i = 0; i < sortedItems.length; i += 1) {
      const marker = cameraMarkers[i % cameraMarkers.length];
      const point = marker.getLatLng();
      routePoints.push([point.lat, point.lng]);
    }
  }

  const polyline = L.polyline(routePoints, {
    color: "#7c3aed",
    weight: 6,
    opacity: 0.9,
    lineCap: "round",
  }).addTo(routeLayer);

  const start = routePoints[0];
  const end = routePoints[routePoints.length - 1];
  L.marker(start, { icon: startIcon }).bindPopup("Départ").addTo(routeLayer);
  L.marker(end, { icon: endIcon }).bindPopup("Arrivée").addTo(routeLayer);

  let distance = 0;
  for (let i = 1; i < routePoints.length; i += 1) {
    distance += haversineKm(routePoints[i - 1][0], routePoints[i - 1][1], routePoints[i][0], routePoints[i][1]);
  }

  updateTripCard({
    status: simulated
      ? `Trajet simulé pour ${plaque.toUpperCase()} (pas de GPS sur les anciens passages).`
      : `Trajet réel chargé pour ${plaque.toUpperCase()}.`,
    points: routePoints.length,
    distance,
    lastPassage: sortedItems.at(-1)?.date_heure || "-",
  });

  const bounds = polyline.getBounds();
  if (bounds && bounds.isValid()) {
    map.flyToBounds(bounds, { padding: [60, 60], duration: 0.8 });
  }
}

function setUserPosition(lat, lng, accuracyMeters = null) {
  userLayer.clearLayers();
  userMarker = L.marker([lat, lng], { icon: userIcon }).addTo(userLayer).bindPopup("Votre position");
  if (accuracyMeters && Number.isFinite(accuracyMeters)) {
    userAccuracyCircle = L.circle([lat, lng], {
      radius: accuracyMeters,
      color: "#2563eb",
      fillColor: "#3b82f6",
      fillOpacity: 0.08,
      weight: 1,
    }).addTo(userLayer);
  }
  map.flyTo([lat, lng], 15, { duration: 0.7 });
}

async function centerOnUser() {
  if (!navigator.geolocation) {
    updateTripCard({ status: "Géolocalisation non supportée par ce navigateur." });
    return;
  }
  navigator.geolocation.getCurrentPosition(
    (position) => {
      setUserPosition(position.coords.latitude, position.coords.longitude, position.coords.accuracy);
      updateTripCard({ status: "Position actuelle affichée." });
    },
    (error) => {
      updateTripCard({ status: error.message || "Impossible de récupérer votre position." });
    },
    { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 }
  );
}

async function bootstrapMapData({ fit = true } = {}) {
  const [cameraData, zoneData] = await Promise.all([loadCameras(), loadZones()]);
  updateMapKpis(cameraData.count, zoneData.count);
  if (fit) fitToMapData(cameraData.bounds || [], zoneData.bounds || []);
}

document.getElementById("btn-trajectory")?.addEventListener("click", async () => {
  const plaqueInput = document.getElementById("plaque");
  const plaque = GTSearch?.extractPlaque(plaqueInput?.value || "") || plaqueInput?.value.trim() || "";
  if (!plaque) {
    updateTripCard({ status: "Veuillez saisir une plaque pour tracer le trajet." });
    return;
  }
  await loadTrajectory(plaque);
});

if (window.GTSearch) {
  GTSearch.bindVehicleAutocomplete(document.getElementById("plaque"), {
    onSelect: async (vehicle) => {
      if (vehicle?.plaque) await loadTrajectory(vehicle.plaque);
    },
  });
}

document.getElementById("btn-refresh-map")?.addEventListener("click", async () => {
  await bootstrapMapData({ fit: false });
});

document.getElementById("btn-center-me")?.addEventListener("click", async () => {
  await centerOnUser();
});

document.getElementById("btn-reset-view")?.addEventListener("click", async () => {
  await bootstrapMapData({ fit: true });
});

document.getElementById("btn-map-style-light")?.addEventListener("click", () => setMapStyle("light"));
document.getElementById("btn-map-style-dark")?.addEventListener("click", () => setMapStyle("dark"));

setMapStyle("light");
updateTripCard({ status: "Carte prête. Saisissez une plaque pour afficher le trajet." });
bootstrapMapData({ fit: true });
