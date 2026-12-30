// Python in the browser. Everything runs on the visitor's machine, nothing is sent anywhere.
const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/";
let python, loaded = new Set(["base"]);

const ready = (async () => {
  const {loadPyodide} = await import(PYODIDE + "pyodide.mjs");
  const [py, zip, lab] = await Promise.all([loadPyodide({indexURL: PYODIDE}), fetch("library.zip").then(r => r.arrayBuffer()), fetch("lab.py").then(r => r.text())]);
  py.FS.mkdirTree("/hunt/lib");
  py.unpackArchive(zip, "zip", {extractDir: "/hunt/lib"});
  py.FS.writeFile("/hunt/lib/lab.py", lab);
  py.runPython("import sys; sys.path.insert(0, '/hunt/lib'); import lab");
  python = py;
})();

onmessage = async ({data: {id, name, args}}) => {
  try {
    await ready;
    if (name === "choose") {
      const row = args[0], missing = row.needs.filter(n => !loaded.has(n));
      if (missing.length) { await python.loadPackage(missing); missing.forEach(n => loaded.add(n)); }
      args = [{...row, root: "/hunt/lib/" + row.root}, args[1]];
    }
    const call = python.globals.get("lab").call;
    postMessage({id, ...JSON.parse(call(name, JSON.stringify(args)))});
  } catch (error) {
    postMessage({id, error: String(error.message || error).trim().split("\n").pop()});
  }
};
