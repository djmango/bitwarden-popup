import { BreakpointObserver } from "@angular/cdk/layout";
import { CdkVirtualScrollViewport, ScrollingModule } from "@angular/cdk/scrolling";
import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  computed,
  inject,
  input,
  linkedSignal,
  signal,
  viewChild,
} from "@angular/core";
import { takeUntilDestroyed, toSignal } from "@angular/core/rxjs-interop";
import { FormsModule } from "@angular/forms";
import { debounceTime, map, Subject } from "rxjs";

import { JslibModule } from "@bitwarden/angular/jslib.module";
import { AccountService } from "@bitwarden/common/auth/abstractions/account.service";
import { I18nService } from "@bitwarden/common/platform/abstractions/i18n.service";
import { CollectionId } from "@bitwarden/common/types/guid";
import { SearchTextDebounceInterval } from "@bitwarden/common/vault/services/search.service";
import { CipherViewLikeUtils } from "@bitwarden/common/vault/utils/cipher-view-like-utils";
import { IconButtonModule, MenuModule, SearchModule } from "@bitwarden/components";
import { MY_ITEMS_ROUTE, VaultScope, VaultScopeType } from "@bitwarden/vault";

import { CurrentAccountComponent } from "../../../../../auth/popup/account-switching/current-account.component";
import { PopupVaultToolsComponent } from "../../../../../platform/popup/layout/popup-vault-tools.component";
import { VaultPopupItemsService } from "../../../services/vault-popup-items.service";
import { VaultPopupListFiltersService } from "../../../services/vault-popup-list-filters.service";
import {
  VaultPopupListTableService,
  VaultTableRow,
} from "../../../services/vault-popup-list-table.service";
import {
  NewItemDropdownComponent,
  NewItemInitialValues,
} from "../new-item-dropdown/new-item-dropdown.component";
import { VaultListFiltersComponent } from "../vault-list-filters/vault-list-filters.component";
import { VaultSwitcherComponent } from "../vault-switcher/vault-switcher.component";

import { PopupCipherViewLike } from "../../../views/popup-cipher.view";

import { ToolbarInspectorComponent } from "./toolbar-inspector.component";

const narrowQuery = "(max-width: 519px)";
const sectionLabels = {
  allItems: "allItems",
  favorites: "favorites",
  autofill: "itemSuggestions",
} as const;

@Component({
  selector: "app-toolbar-vault",
  templateUrl: "./toolbar-vault.component.html",
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [
    CurrentAccountComponent,
    FormsModule,
    IconButtonModule,
    JslibModule,
    MenuModule,
    NewItemDropdownComponent,
    PopupVaultToolsComponent,
    ScrollingModule,
    SearchModule,
    ToolbarInspectorComponent,
    VaultListFiltersComponent,
    VaultSwitcherComponent,
  ],
  host: { class: "tw-h-full tw-flex tw-flex-col tw-min-h-0 tw-bg-bg-primary tw-text-main" },
  styles: `
    .searchbar {
      display: flex;
      align-items: center;
      gap: 8px;
      padding: 6px 12px;
      min-height: 52px;
      border-bottom: 1px solid var(--color-border-base);
    }
    bit-search {
      flex: 1;
      min-width: 0;
    }
    .workspace {
      display: grid;
      grid-template-columns: minmax(0, 41%) minmax(0, 1fr);
      flex: 1;
      min-height: 0;
    }
    .list {
      min-width: 0;
      min-height: 0;
      display: flex;
      flex-direction: column;
      border-inline-end: 1px solid var(--color-border-base);
      background: var(--color-bg-secondary);
    }
    .listbar {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 4px;
      padding: 4px 8px;
    }
    .list-title {
      display: inline-flex;
      gap: 6px;
      align-items: center;
      background: none;
      border: 0;
      color: var(--color-fg-heading);
      font: inherit;
      font-weight: 600;
      padding: 5px 6px;
      cursor: pointer;
    }
    .filter-panel {
      padding: 0 8px 8px;
      max-height: 45%;
      overflow: auto;
    }
    .results {
      flex: 1;
      min-height: 0;
      outline-offset: -2px;
    }
    .row {
      box-sizing: border-box;
      display: flex;
      align-items: center;
      gap: 10px;
      height: 54px;
      width: calc(100% - 12px);
      margin: 0 6px;
      padding: 6px 9px;
      border: 0;
      border-radius: 8px;
      background: none;
      color: var(--color-fg-heading);
      text-align: start;
      font: inherit;
      cursor: pointer;
    }
    .row:hover {
      background: var(--color-bg-tertiary);
    }
    .row[aria-selected="true"] {
      background: var(--color-bg-brand-soft);
      box-shadow: inset 3px 0 var(--color-bg-brand);
    }
    .tile {
      width: 32px;
      height: 32px;
      flex: none;
      display: grid;
      place-items: center;
      border-radius: 8px;
      background: var(--color-bg-primary);
      border: 1px solid var(--color-border-base);
    }
    .lines {
      display: grid;
      min-width: 0;
      gap: 2px;
      flex: 1;
    }
    .name,
    .sub {
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }
    .name {
      font-weight: 600;
      font-size: 14px;
    }
    .sub {
      font-size: 12px;
      color: var(--color-fg-body-subtle);
    }
    .detail {
      min-width: 0;
      min-height: 0;
      overflow: auto;
      outline-offset: -2px;
      padding: 12px 14px;
      overflow-wrap: anywhere;
    }
    .empty {
      margin: 16px 12px;
      color: var(--color-fg-body-subtle);
    }
    .workspace.narrow {
      grid-template-columns: minmax(0, 1fr);
    }
    .narrow .list {
      border: 0;
    }
    .narrow .detail {
      padding-top: 6px;
    }
    @media (max-width: 399px) {
      .searchbar {
        gap: 4px;
        padding: 6px;
      }
    }
  `,
})
export class ToolbarVaultComponent {
  readonly scoped = input(false);
  readonly scope = input<VaultScope | null>(null);
  readonly loading = input(true);
  readonly deactivated = input(false);
  readonly canCreate = input(false);
  readonly initialValues = input<NewItemInitialValues | null>(null);
  protected readonly createDefaults = computed(() => {
    const scope = this.scoped() ? this.scope() : null;
    const values = this.initialValues() ?? {};
    return scope?.type === VaultScopeType.Organization
      ? {
          ...values,
          organizationId: scope.organizationId,
          collectionId:
            scope.collectionId === MY_ITEMS_ROUTE
              ? undefined
              : (scope.collectionId as CollectionId | undefined),
        }
      : values;
  });
  private readonly breakpoints = inject(BreakpointObserver);
  protected readonly narrow = toSignal(
    this.breakpoints.observe(narrowQuery).pipe(map((s) => s.matches)),
    { initialValue: this.breakpoints.isMatched(narrowQuery) },
  );
  private readonly items = inject(VaultPopupItemsService);
  private readonly table = inject(VaultPopupListTableService);
  protected readonly userId = toSignal(
    inject(AccountService).activeAccount$.pipe(map((a) => a?.id)),
  );
  private readonly allRows = toSignal(this.table.rows$, { initialValue: [] });
  protected readonly suspended = toSignal(this.table.suspendedVault$, { initialValue: false });
  private readonly filter = toSignal(inject(VaultPopupListFiltersService).filterFunction$);
  private readonly chosenSection = signal<VaultTableRow["_section"] | null>(null);
  protected readonly section = computed(
    () =>
      this.chosenSection() ?? (this.availableSections().has("autofill") ? "autofill" : "allItems"),
  );
  protected readonly sectionLabels = sectionLabels;
  protected readonly searching = toSignal(this.table.hasSearchText$, { initialValue: false });
  protected readonly hasItems = toSignal(this.table.hasItems$, { initialValue: false });
  protected readonly availableSections = computed(
    () => new Set(this.allRows().map((r) => r._section)),
  );
  protected readonly resultRows = computed(() => {
    if (this.suspended() || this.deactivated()) {
      return [];
    }
    // Each section contains a cipher at most once. Never repeat a suggested or favorite row.
    const rows = this.allRows().filter(
      (r) => r._section === (this.searching() ? "allItems" : this.section()),
    );
    const predicate = this.filter();
    return this.scoped() && predicate
      ? predicate(rows.map((r) => r.cipher))
      : rows.map((r) => r.cipher);
  });
  protected readonly filtersOpen = signal(false);
  protected readonly i18n = inject(I18nService);
  protected readonly utils = CipherViewLikeUtils;
  protected readonly query = linkedSignal(this.items.searchText);
  private readonly queryChanges = new Subject<string>();
  private readonly selectedId = signal<PopupCipherViewLike["id"] | null>(null);
  protected readonly selected = computed(() => {
    const rows = this.resultRows();
    return rows.find((r) => r.id === this.selectedId()) ?? rows[0];
  });
  protected readonly selection = computed(() => {
    const owner = this.userId();
    const row = this.selected();
    return owner && row ? [{ owner, row, key: `${owner}:${row.id}` }] : [];
  });
  private readonly openedId = signal<PopupCipherViewLike["id"] | null>(null);
  protected readonly showDetail = computed(
    () => !!this.selected() && (!this.narrow() || this.openedId() === this.selected()?.id),
  );
  protected readonly rowHeight = 54;
  protected readonly trackCipher = (_: number, cipher: PopupCipherViewLike) => cipher.id;
  private readonly list = viewChild(CdkVirtualScrollViewport);
  private readonly detail = viewChild<ElementRef<HTMLElement>>("detail");
  private readonly search = viewChild<{ getFocusTarget(): HTMLInputElement | undefined }>(
    "searchBox",
  );

  constructor() {
    this.queryChanges
      .pipe(debounceTime(SearchTextDebounceInterval), takeUntilDestroyed())
      .subscribe((text) => {
        if (this.scoped()) {
          this.items.applyScopedFilter(text);
        } else {
          this.items.applyFilter(text);
        }
      });
  }

  protected searchChanged(text: string) {
    this.query.set(text);
    this.openedId.set(null);
    this.selectedId.set(null);
    this.queryChanges.next(text);
    this.list()?.scrollToIndex(0);
  }

  protected changeSection(section: VaultTableRow["_section"]) {
    this.chosenSection.set(section);
    this.selectedId.set(null);
    this.openedId.set(null);
    this.list()?.scrollToIndex(0);
  }

  protected open(id: PopupCipherViewLike["id"]) {
    if (!id) {
      return;
    }
    this.selectedId.set(id);
    this.openedId.set(id);
    requestAnimationFrame(() => this.detail()?.nativeElement.focus({ preventScroll: true }));
  }

  protected backToList() {
    this.openedId.set(null);
    requestAnimationFrame(() => {
      // In a narrow popup the list viewport was unmounted while the item was open.
      if (this.narrow()) {
        const index = this.resultRows().findIndex((row) => row.id === this.selected()?.id);
        if (index >= 0) {
          this.list()?.scrollToIndex(index);
        }
      }
      this.focusList();
    });
  }

  private focusList() {
    this.list()?.elementRef.nativeElement.focus({ preventScroll: true });
  }

  protected navigate(event: KeyboardEvent, fromSearch = false) {
    if (
      event.isComposing ||
      event.defaultPrevented ||
      event.altKey ||
      event.metaKey ||
      event.shiftKey ||
      (fromSearch && !(event.target instanceof HTMLInputElement))
    ) {
      return;
    }
    const rows = this.resultRows();
    const index = rows.findIndex((r) => r.id === this.selected()?.id);
    if (index === -1) {
      return;
    }
    let next = index;
    if (
      (!event.ctrlKey && event.key === "ArrowDown") ||
      (event.key === "j" && (event.ctrlKey || !fromSearch))
    ) {
      next++;
    } else if (
      (!event.ctrlKey && event.key === "ArrowUp") ||
      (event.key === "k" && (event.ctrlKey || !fromSearch))
    ) {
      next--;
    } else if (!fromSearch && !event.ctrlKey && event.key === "Home") {
      next = 0;
    } else if (!fromSearch && !event.ctrlKey && event.key === "End") {
      next = rows.length - 1;
    } else if (
      !event.ctrlKey &&
      (event.key === "Enter" || (!fromSearch && event.key === "ArrowRight"))
    ) {
      event.preventDefault();
      this.open(rows[index].id);
      return;
    } else if (!fromSearch && !event.ctrlKey && event.key === "Escape") {
      event.preventDefault();
      this.search()?.getFocusTarget()?.focus();
      return;
    } else {
      return;
    }
    event.preventDefault();
    this.openedId.set(null);
    next = Math.max(0, Math.min(next, rows.length - 1));
    this.selectedId.set(rows[next].id ?? null);
    const list = this.list();
    if (list) {
      const offset = list.measureScrollOffset();
      const top = next * this.rowHeight;
      if (top < offset) {
        list.scrollToOffset(top);
      } else if (top + this.rowHeight > offset + list.getViewportSize()) {
        list.scrollToOffset(top + this.rowHeight - list.getViewportSize());
      }
    }
    this.focusList();
  }
}
