import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import "./styles.css";

// Tabs use the native `focusgroup` attribute for arrow-key navigation. Load the polyfill
// only where the browser lacks it (it also infers the tablist / tab roles there).
if (!Object.hasOwn(HTMLElement.prototype, "focusGroup")) {
  import("@microsoft/focusgroup-polyfill/shadowless").then(({ polyfillBodyAndObserve }) => polyfillBodyAndObserve());
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
