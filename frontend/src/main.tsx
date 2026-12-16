import "@fontsource/ibm-plex-mono/400.css";
import "@fontsource/ibm-plex-sans/400.css";
import "@fontsource/ibm-plex-sans/500.css";
import "@fontsource/ibm-plex-sans/600.css";

import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { App } from "@/app";

import "./index.css";

const root = document.getElementById("root");
if (!root) throw new Error("The page has no element with the id 'root'.");

createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
