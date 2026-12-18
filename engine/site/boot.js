// Public website only: load Python (Pyodide) and the insurer package into the
// visitor's browser, so the whole company runs here with no server and no key.
(() => {
  const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/";
  const say = (text) => {
    const b = document.getElementById("boot");
    if (b) { b.hidden = !text; b.textContent = text; }
  };
  const loadScript = (src) => new Promise((ok, fail) => {
    const s = document.createElement("script");
    s.src = src; s.onload = ok; s.onerror = () => fail(new Error("could not load " + src));
    document.head.append(s);
  });
  window.insurerReady = (async () => {
    say("Loading the company into your browser (about 10 MB, first visit only)...");
    try {
      await loadScript(PYODIDE + "pyodide.js");
      const py = await loadPyodide({ indexURL: PYODIDE });
      const zip = await (await fetch("insurer.zip", { cache: "no-cache" })).arrayBuffer();
      py.unpackArchive(zip, "zip", { extractDir: "/home/pyodide/app" });
      py.runPython("import sys; sys.path.insert(0, '/home/pyodide/app')");
      const mod = py.pyimport("insurer.sandbox.browser");
      window.insurerBrowser = async (method, path, body) => mod.call(method, path, body);
      say("");
    } catch (e) {
      say("Could not start the simulation in this browser: " + e.message);
      throw e;
    }
  })();
})();
