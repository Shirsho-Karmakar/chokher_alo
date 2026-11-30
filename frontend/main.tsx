import "vite/modulepreload-polyfill";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import App from "./App";
import { SessionProvider } from "./components/SessionProvider";
import "./styles.css";

const root = document.getElementById("storefront-root");
if (!root) throw new Error("Storefront root was not found.");
createRoot(root).render(<StrictMode><BrowserRouter><SessionProvider><App /></SessionProvider></BrowserRouter></StrictMode>);
