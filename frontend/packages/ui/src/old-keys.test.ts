import { describe, expect, it } from "vitest";
import { moveOldKeys } from "./old-keys";

describe("the keys kept under the platform's old name", () => {
  it("are moved once to the new name, the old ones dropped, a new one already kept left as it is", () => {
    localStorage.clear();
    localStorage.setItem("ag-dashboard-layout", '{"tabs":[1]}');
    localStorage.setItem("ag-dashboard-theme", "dark");
    localStorage.setItem("ag-platform-theme", "light"); // kept since: the newer
    localStorage.setItem("launcher-start", "{}"); // another name: not ours to move
    expect(moveOldKeys(localStorage)).toEqual(["ag-platform-layout"]);
    expect(localStorage.getItem("ag-platform-layout")).toBe('{"tabs":[1]}');
    expect(localStorage.getItem("ag-platform-theme")).toBe("light");
    expect(localStorage.getItem("ag-dashboard-layout")).toBeNull();
    expect(localStorage.getItem("ag-dashboard-theme")).toBeNull();
    expect(localStorage.getItem("launcher-start")).toBe("{}");
    expect(moveOldKeys(localStorage)).toEqual([]); // once
  });

  it("are moved in this tab's sessionStorage too", () => {
    sessionStorage.clear();
    sessionStorage.setItem("ag-dashboard-drafts", '{"c1":"half a"}');
    expect(moveOldKeys(sessionStorage)).toEqual(["ag-platform-drafts"]);
    expect(sessionStorage.getItem("ag-platform-drafts")).toBe('{"c1":"half a"}');
  });
});
