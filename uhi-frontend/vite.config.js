import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Vite = il "motore di sviluppo": serve l'app in locale (npm run dev)
// e la impacchetta per il rilascio (npm run build).
export default defineConfig({
  plugins: [react()],
});
