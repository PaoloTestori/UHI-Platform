import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App.jsx";

import "leaflet/dist/leaflet.css"; // gli stili di Leaflet: senza, la mappa è rotta
import "./styles.css";

// Punto d'ingresso: prende il <div id="root"> dell'index.html
// e ci "monta" dentro il componente App.
ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
