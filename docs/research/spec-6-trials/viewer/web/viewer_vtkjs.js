// Spec 6 trial: vtk.js renders a .vtp surface with a point field (bundled with esbuild).
import "@kitware/vtk.js/Rendering/Profiles/Geometry";
import vtkGenericRenderWindow from "@kitware/vtk.js/Rendering/Misc/GenericRenderWindow";
import vtkXMLPolyDataReader from "@kitware/vtk.js/IO/XML/XMLPolyDataReader";
import vtkMapper from "@kitware/vtk.js/Rendering/Core/Mapper";
import vtkActor from "@kitware/vtk.js/Rendering/Core/Actor";

async function main() {
  const t0 = performance.now();
  const view = vtkGenericRenderWindow.newInstance({ background: [1, 1, 1] });
  view.setContainer(document.getElementById("view"));
  view.resize();
  const buf = await (await fetch("surface_0.vtp")).arrayBuffer();
  const reader = vtkXMLPolyDataReader.newInstance();
  reader.parseAsArrayBuffer(buf);
  const poly = reader.getOutputData(0);
  const field = poly.getPointData().getArrayByName("field");
  const mapper = vtkMapper.newInstance({ scalarVisibility: true });
  mapper.setInputData(poly);
  mapper.setScalarModeToUsePointFieldData();
  mapper.setColorByArrayName("field");
  mapper.setScalarRange(...field.getRange());
  const actor = vtkActor.newInstance();
  actor.setMapper(mapper);
  view.getRenderer().addActor(actor);
  view.getRenderer().resetCamera();
  view.getRenderWindow().render();
  const gl = document.querySelector("canvas").getContext("webgl2") ? "webgl2" : "webgl?";
  window.result = {
    ok: true,
    ms: Math.round(performance.now() - t0),
    points: poly.getNumberOfPoints(),
    cells: poly.getNumberOfPolys(),
    range: field.getRange(),
    gl,
  };
}
main().catch((e) => { window.result = { ok: false, error: String(e) }; });
