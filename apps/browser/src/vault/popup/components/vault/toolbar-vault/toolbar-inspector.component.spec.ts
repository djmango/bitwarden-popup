import { Component, ChangeDetectionStrategy, input, NO_ERRORS_SCHEMA } from "@angular/core";
import { TestBed } from "@angular/core/testing";
import { BehaviorSubject } from "rxjs";

import { EventCollectionService } from "@bitwarden/common/dirt/event-logs";
import { I18nService } from "@bitwarden/common/platform/abstractions/i18n.service";
import { CipherService } from "@bitwarden/common/vault/abstractions/cipher.service";
import { CipherRepromptType, CipherType } from "@bitwarden/common/vault/enums";
import { CipherView } from "@bitwarden/common/vault/models/view/cipher.view";
import { DialogService } from "@bitwarden/components";
import { I18nPipe } from "@bitwarden/ui-common";
import { PasswordRepromptService } from "@bitwarden/vault";

import { ToolbarInspectorComponent } from "./toolbar-inspector.component";

@Component({
  selector: "app-cipher-view",
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: "{{ cipher().name }}",
})
class NativeFieldsStub {
  readonly cipher = input.required<CipherView>();
}

describe("ToolbarInspectorComponent", () => {
  const protectedRow = {
    id: "item-a",
    type: CipherType.Login,
    name: "protected",
    reprompt: CipherRepromptType.Password,
  } as CipherView;
  let full: BehaviorSubject<CipherView | undefined>;
  let load: jest.Mock;
  const prompt = jest.fn();
  beforeEach(() => {
    prompt.mockReset();
    full = new BehaviorSubject<CipherView | undefined>(protectedRow);
    load = jest.fn(() => full);
    TestBed.configureTestingModule({
      providers: [
        { provide: CipherService, useValue: { cipherView$: load } },
        { provide: EventCollectionService, useValue: { collect: jest.fn() } },
        { provide: DialogService, useValue: {} },
        { provide: PasswordRepromptService, useValue: { passwordRepromptCheck: prompt } },
        { provide: I18nService, useValue: { t: (key: string) => key } },
      ],
    }).overrideComponent(ToolbarInspectorComponent, {
      set: { imports: [NativeFieldsStub, I18nPipe], schemas: [NO_ERRORS_SCHEMA] },
    });
  });
  function render(row = protectedRow) {
    const fixture = TestBed.createComponent(ToolbarInspectorComponent);
    fixture.componentRef.setInput("row", row);
    fixture.componentRef.setInput("owner", "owner-a");
    fixture.detectChanges();
    return fixture;
  }
  it("does not fetch or mount protected fields on selection, or after cancellation", async () => {
    prompt.mockResolvedValue(false);
    const f = render();
    expect(load).not.toHaveBeenCalled();
    expect(prompt).not.toHaveBeenCalled();
    f.nativeElement.querySelector("button").click();
    await f.whenStable();
    expect(prompt).toHaveBeenCalledWith(protectedRow);
    expect(load).not.toHaveBeenCalled();
    expect(f.nativeElement.querySelector("app-cipher-view")).toBeNull();
  });
  it("mounts the native fields only after authorization and removes them if the item goes away", async () => {
    prompt.mockResolvedValue(true);
    const f = render();
    f.nativeElement.querySelector("button").click();
    await f.whenStable();
    f.detectChanges();
    expect(load).toHaveBeenCalledWith("owner-a", "item-a");
    expect(f.nativeElement.querySelector("app-cipher-view")).not.toBeNull();
    full.next(undefined);
    f.detectChanges();
    expect(f.nativeElement.querySelector("app-cipher-view")).toBeNull();
  });
  it("does not apply a late grant to another item or account", async () => {
    let answer!: (value: boolean) => void;
    prompt.mockReturnValue(new Promise<boolean>((resolve) => (answer = resolve)));
    const f = render();
    f.nativeElement.querySelector("button").click();
    f.componentRef.setInput("owner", "owner-b");
    f.componentRef.setInput("row", { ...protectedRow, id: "item-b" });
    f.detectChanges();
    answer(true);
    await f.whenStable();
    f.detectChanges();
    expect(load).not.toHaveBeenCalled();
    expect(f.nativeElement.querySelector("app-cipher-view")).toBeNull();
  });
  it("requires reprompt when the full view has stricter policy than the list row", async () => {
    const f = render({ ...protectedRow, reprompt: CipherRepromptType.None } as CipherView);
    await f.whenStable();
    f.detectChanges();
    expect(f.nativeElement.querySelector("app-cipher-view")).toBeNull();
    expect(f.nativeElement.querySelector("button")).not.toBeNull();
  });
});
