import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "../../../styles/app.css";
import { FoundationPage } from "./FoundationPage";

createRoot(document.getElementById("root")!).render(<StrictMode><FoundationPage /></StrictMode>);
