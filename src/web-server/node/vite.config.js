import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The production build goes into the web-server jar (served by Spring Boot as static content).
// "npm run dev" serves the front end on port 5173 and forwards the API and the login to a web-server on localhost:8080.
const backend = "http://localhost:8080";

export default defineConfig({
    plugins: [react()],
    build: {
        // Maven passes --outDir (target/web-server/build/classes/static); this default is the same folder.
        outDir: "../../../target/web-server/build/classes/static",
        emptyOutDir: true,
        sourcemap: false,
    },
    server: {
        port: 5173,
        proxy: {
            "/api": backend,
            "/oauth2": backend,
            "/login": backend,
            "/logout": backend,
        },
    },
    test: {
        environment: "jsdom",
        setupFiles: ["./src/test/setup.js"],
        css: false,
        restoreMocks: true,
    },
});
