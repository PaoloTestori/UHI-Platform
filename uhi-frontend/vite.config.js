import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { resolve } from "path";
 
export default defineConfig({
  plugins: [react()],
  build: {
    rollupOptions: {
      input: {
        // la piattaforma a 111 citta', invariata
        index: resolve(__dirname, "index.html"),
        // la verticale su Milano
        milano: resolve(__dirname, "milano.html"),
      },
    },
  },
});
