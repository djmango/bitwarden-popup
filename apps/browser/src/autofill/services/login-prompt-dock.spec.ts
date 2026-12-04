import { loginPromptDock } from "./login-prompt-dock";

describe("login prompt placement", () => {
  it("prefers the top center, clear of the sign-in form", () => {
    expect(loginPromptDock(900, 600, [{ left: 255, right: 645, top: 180, bottom: 440 }])).toEqual({
      top: 12,
      left: 310,
      width: 280,
    });
  });
  it("moves to a clear corner rather than covering a top control", () => {
    expect(loginPromptDock(900, 600, [{ left: 360, right: 500, top: 0, bottom: 90 }])?.left).toBe(
      612,
    );
  });
  it("uses the bottom on a narrow screen when the form begins at the top", () => {
    expect(loginPromptDock(320, 600, [{ left: 0, right: 320, top: 0, bottom: 330 }])?.top).toBe(
      482,
    );
  });
  it("suppresses the automatic panel if every available spot would obscure a control", () => {
    expect(loginPromptDock(320, 180, [{ left: 0, right: 320, top: 10, bottom: 169 }])).toBeNull();
  });
});
