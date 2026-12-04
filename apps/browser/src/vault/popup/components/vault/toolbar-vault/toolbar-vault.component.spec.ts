import { BreakpointObserver } from "@angular/cdk/layout";
import { CdkVirtualScrollViewport, ScrollingModule } from "@angular/cdk/scrolling";
import { ChangeDetectionStrategy, Component, input, NO_ERRORS_SCHEMA, signal } from "@angular/core";
import { TestBed, fakeAsync, tick } from "@angular/core/testing";
import { FormsModule } from "@angular/forms";
import { BehaviorSubject, of } from "rxjs";

import { AccountService } from "@bitwarden/common/auth/abstractions/account.service";
import { I18nService } from "@bitwarden/common/platform/abstractions/i18n.service";
import { CipherType } from "@bitwarden/common/vault/enums";
import { SearchTextDebounceInterval } from "@bitwarden/common/vault/services/search.service";
import { SearchModule } from "@bitwarden/components";
import { I18nPipe } from "@bitwarden/ui-common";

import { VaultPopupItemsService } from "../../../services/vault-popup-items.service";
import { VaultPopupListFiltersService } from "../../../services/vault-popup-list-filters.service";
import { VaultPopupListTableService } from "../../../services/vault-popup-list-table.service";
import { PopupCipherViewLike } from "../../../views/popup-cipher.view";

import { ToolbarVaultComponent } from "./toolbar-vault.component";

@Component({
  selector: "app-toolbar-inspector",
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: "{{row().name}}",
})
class InspectorStub {
  readonly row = input.required<PopupCipherViewLike>();
}

describe("Toolbar vault keyboard selection", () => {
  beforeEach(() => {
    // JSDOM has no layout or element.scrollTo; this suite checks selection, not pixel offsets.
    jest.spyOn(CdkVirtualScrollViewport.prototype, "scrollToOffset").mockImplementation(() => {});
  });
  afterEach(() => jest.restoreAllMocks());

  function setup(narrow: boolean) {
    const a = { id: "a", name: "First", type: CipherType.Login };
    const b = { id: "b", name: "Second", type: CipherType.Login };
    const rows = new BehaviorSubject([
      { cipher: a, _section: "favorites" },
      { cipher: a, _section: "allItems" },
      { cipher: b, _section: "allItems" },
    ]);
    const searching = new BehaviorSubject(false);
    const applyFilter = jest.fn();
    const applyScopedFilter = jest.fn();
    TestBed.configureTestingModule({
      providers: [
        { provide: AccountService, useValue: { activeAccount$: of({ id: "owner" }) } },
        {
          provide: BreakpointObserver,
          useValue: { observe: () => of({ matches: narrow }), isMatched: () => narrow },
        },
        { provide: I18nService, useValue: { t: (k: string) => k } },
        {
          provide: VaultPopupListFiltersService,
          useValue: { filterFunction$: of((items: unknown[]) => items) },
        },
        {
          provide: VaultPopupItemsService,
          useValue: { searchText: signal(""), applyFilter, applyScopedFilter },
        },
        {
          provide: VaultPopupListTableService,
          useValue: {
            suspendedVault$: of(false),
            rows$: rows,
            hasSearchText$: searching,
            hasItems$: of(true),
          },
        },
      ],
    }).overrideComponent(ToolbarVaultComponent, {
      set: {
        imports: [FormsModule, ScrollingModule, SearchModule, I18nPipe, InspectorStub],
        schemas: [NO_ERRORS_SCHEMA],
      },
    });
    const f = TestBed.createComponent(ToolbarVaultComponent);
    f.componentRef.setInput("loading", false);
    f.detectChanges();
    tick();
    f.detectChanges();
    function key(selector: string, key: string) {
      f.nativeElement
        .querySelector(selector)
        .dispatchEvent(new KeyboardEvent("keydown", { key, bubbles: true, cancelable: true }));
      f.detectChanges();
      tick(20);
      f.detectChanges();
    }
    return {
      f,
      key,
      rows,
      applyFilter,
      applyScopedFilter,
      searching,
      detail: () => f.nativeElement.querySelector("app-toolbar-inspector")?.textContent.trim(),
    };
  }
  it("prefers current-page suggestions until a section is explicitly chosen, and searches all items", fakeAsync(() => {
    const { f, rows, searching, detail } = setup(false);
    const matches = [...rows.value, { cipher: rows.value[2].cipher, _section: "autofill" }];
    rows.next(matches);
    f.detectChanges();
    expect(detail()).toBe("Second");
    searching.next(true);
    f.detectChanges();
    expect(detail()).toBe("First");
    searching.next(false);
    f.detectChanges();
    expect(detail()).toBe("Second");
    f.nativeElement.querySelector("bit-menu button").click();
    f.detectChanges();
    expect(detail()).toBe("First");
    rows.next([...matches]);
    f.detectChanges();
    expect(detail()).toBe("First");
  }));
  it("moves the inspector with arrows, clamps at the ends and follows filtered results", fakeAsync(() => {
    const { f, key, rows, detail } = setup(false);
    expect(detail()).toBe("First");
    key("bit-search input", "ArrowDown");
    expect(detail()).toBe("Second");
    key("[role=listbox]", "ArrowDown");
    expect(detail()).toBe("Second");
    key("[role=listbox]", "Home");
    expect(detail()).toBe("First");
    rows.next([
      { cipher: { id: "c", name: "Filtered", type: CipherType.Login }, _section: "allItems" },
    ]);
    f.detectChanges();
    expect(detail()).toBe("Filtered");
  }));
  it("only enters the narrow inspector on activation; Escape returns to the selected row", fakeAsync(() => {
    const { f, key, detail } = setup(true);
    expect(detail()).toBeUndefined();
    key("bit-search input", "ArrowDown");
    expect(detail()).toBeUndefined();
    key("[role=listbox]", "Enter");
    expect(detail()).toBe("Second");
    expect(f.nativeElement.querySelector("[role=listbox]")).toBeNull();
    key(".detail", "Escape");
    expect(detail()).toBeUndefined();
    expect(
      f.nativeElement.querySelector("[role=listbox]").getAttribute("aria-activedescendant"),
    ).toBe("vault-row-b");
  }));
  it.each([false, true])("applies search to the correct native store (scoped: %s)", (scoped) =>
    fakeAsync(() => {
      const { f, applyFilter, applyScopedFilter } = setup(false);
      f.componentRef.setInput("scoped", scoped);
      f.detectChanges();
      const search = f.nativeElement.querySelector("bit-search input");
      search.value = "second";
      search.dispatchEvent(new Event("input", { bubbles: true }));
      tick(SearchTextDebounceInterval + 1);
      expect(scoped ? applyScopedFilter : applyFilter).toHaveBeenCalledWith("second");
      expect(scoped ? applyFilter : applyScopedFilter).not.toHaveBeenCalled();
    })(),
  );
});
