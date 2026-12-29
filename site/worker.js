// Another pair of hands: a Python of its own that grows land when the page asks. See world_base/browser/elsewhere.py.
let work = null;
onmessage = async ({ data }) => {
  if (data.zip) {
    try {
      const { loadPyodide } = await import(data.python + "pyodide.mjs");
      globalThis.lore = { hands: 0 };
      const py = await loadPyodide({ indexURL: data.python });
      await py.loadPackage("numpy", { messageCallback: () => {} });
      py.unpackArchive(data.zip, "zip", { extractDir: "/lore" });
      py.runPython(`
import sys
sys.path.insert(0, "/lore")
from world_base.browser.wide import widen
widen()
from world_base.world import field, plots, stream, surface
from world_base.browser.elsewhere import work
`);
      work = py.runPython("lambda job: work(job.to_bytes())");
      postMessage({ ready: true });
    } catch (why) {
      postMessage({ broken: String(why) });
    }
    return;
  }
  try {
    const made = work(data.job), out = made.toJs();
    made.destroy();
    postMessage({ out }, [out.buffer]);
  } catch (why) {  // Python itself has fallen over: out of memory, most likely
    postMessage({ broken: String(why) });
  }
};
