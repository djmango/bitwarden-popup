import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  computed,
  effect,
  untracked,
  inject,
  input,
  signal,
} from "@angular/core";
import { toObservable, toSignal } from "@angular/core/rxjs-interop";
import { map, of, switchMap, startWith } from "rxjs";

import { JslibModule } from "@bitwarden/angular/jslib.module";
import { BrowserPremiumUpgradePromptService } from "@bitwarden/browser/billing/popup/services/browser-premium-upgrade-prompt.service";
import { EventCollectionService, EventType } from "@bitwarden/common/dirt/event-logs";
import { CipherId, UserId } from "@bitwarden/common/types/guid";
import { CipherService } from "@bitwarden/common/vault/abstractions/cipher.service";
import { PremiumUpgradePromptService } from "@bitwarden/common/vault/abstractions/premium-upgrade-prompt.service";
import { ViewPasswordHistoryService } from "@bitwarden/common/vault/abstractions/view-password-history.service";
import { CipherRepromptType } from "@bitwarden/common/vault/enums";
import { CipherViewLikeUtils } from "@bitwarden/common/vault/utils/cipher-view-like-utils";
import { ButtonModule, DialogService } from "@bitwarden/components";
import {
  CipherViewComponent,
  DecryptionFailureDialogComponent,
  PasswordRepromptService,
} from "@bitwarden/vault";

import { BrowserViewPasswordHistoryService } from "../../../services/browser-view-password-history.service";
import { PopupCipherViewLike } from "../../../views/popup-cipher.view";
import { ItemMoreOptionsComponent } from "../item-more-options/item-more-options.component";

@Component({
  selector: "app-toolbar-inspector",
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [ButtonModule, CipherViewComponent, ItemMoreOptionsComponent, JslibModule],
  providers: [
    { provide: ViewPasswordHistoryService, useClass: BrowserViewPasswordHistoryService },
    { provide: PremiumUpgradePromptService, useClass: BrowserPremiumUpgradePromptService },
  ],
  template: `
    @if (visibleCipher(); as cipher) {
      <app-cipher-view [cipher]="cipher">
        <app-item-more-options
          slot="button"
          class="tw-flex tw-items-center tw-gap-2 tw-mt-2"
          inspector
          [cipher]="cipher"
        />
      </app-cipher-view>
    } @else if (failed() || protectedItem()) {
      <div class="tw-flex tw-items-center tw-gap-3">
        <app-vault-icon [cipher]="row()" />
        <h2 class="tw-m-0 tw-text-lg">{{ row().name }}</h2>
      </div>
      <button
        class="tw-mt-4"
        type="button"
        bitButton
        buttonType="secondary"
        (click)="openProtected()"
      >
        {{ (failed() ? "decryptionError" : "viewItem") | i18n }}
      </button>
      @if (failed()) {
        <app-item-more-options [cipher]="row()" />
      }
    }
  `,
  styles: `
    :host {
      display: block;
      min-width: 0;
    }
    :host ::ng-deep app-cipher-view app-item-details-v2 bit-card {
      padding: 0;
      background: transparent;
      border: 0;
      box-shadow: none;
    }
    :host ::ng-deep app-cipher-view section {
      margin-bottom: 12px;
    }
    :host ::ng-deep app-cipher-view bit-card {
      padding: 10px;
    }
    :host ::ng-deep app-item-details-v2 bit-card {
      display: grid;
      grid-template-columns: minmax(0, 1fr) auto;
      align-items: center;
      gap: 8px;
    }
    :host ::ng-deep app-item-details-v2 bit-card > div:first-child {
      grid-row: 2;
      grid-column: 1 / -1;
    }
    :host ::ng-deep app-item-details-v2 bit-card > div:nth-child(2) {
      margin: 0;
    }
    :host ::ng-deep app-item-details-v2 [slot="button"] {
      margin-top: 0;
    }
    :host
      ::ng-deep
      app-cipher-view
      :is(app-login-credentials-view, app-autofill-options-view)
      bit-section-header {
      position: absolute;
      inline-size: 1px;
      block-size: 1px;
      overflow: hidden;
      clip-path: inset(50%);
    }
    :host
      ::ng-deep
      app-cipher-view
      :is(app-login-credentials-view, app-autofill-options-view)
      bit-card {
      padding: 0;
      border: none;
      background: transparent;
      box-shadow: none;
    }
    :host ::ng-deep app-cipher-view bit-form-field {
      padding: 6px 9px;
      margin: 0;
      border-radius: 6px;
    }
    :host ::ng-deep app-cipher-view bit-form-field:is(:focus-within, :hover) {
      background: var(--color-bg-secondary);
    }
    :host ::ng-deep app-cipher-view bit-form-field [bitfieldcontainer] {
      border-color: transparent;
      background: transparent;
      box-shadow: none;
    }
    :host ::ng-deep app-cipher-view bit-form-field bit-label {
      color: var(--color-fg-brand, var(--color-fg-body-subtle));
      font-size: 12px;
    }
    :host ::ng-deep app-cipher-view app-item-details-v2 h2 {
      margin-block: 0;
    }
  `,
})
export class ToolbarInspectorComponent {
  // The parent keys this component by account AND item. Nothing authorized or revealed is cached.
  readonly owner = input.required<UserId>();
  readonly row = input.required<PopupCipherViewLike>();
  private readonly service = inject(CipherService);
  private readonly reprompt = inject(PasswordRepromptService);
  private readonly dialog = inject(DialogService);
  private readonly events = inject(EventCollectionService);
  private readonly destroy = inject(DestroyRef);
  private readonly itemKey = computed(() => `${this.owner()}:${this.row().id}`);
  private readonly grant = signal<string | null>(null);
  private readonly authorized = computed(() => this.grant() === this.itemKey());
  protected readonly failed = computed(() => CipherViewLikeUtils.decryptionFailure(this.row()));
  private readonly loadId = computed(() => {
    const row = this.row();
    return !this.failed() && (row.reprompt === CipherRepromptType.None || this.authorized())
      ? { owner: this.owner(), id: row.id as CipherId }
      : undefined;
  });
  private readonly loaded = toSignal(
    toObservable(this.loadId).pipe(
      switchMap((target) =>
        target
          ? this.service.cipherView$(target.owner, target.id).pipe(
              map((cipher) => ({ owner: target.owner, cipher })),
              startWith(undefined),
            )
          : of(undefined),
      ),
    ),
  );
  private readonly full = computed(() =>
    this.loaded()?.owner === this.owner() ? this.loaded()?.cipher : undefined,
  );
  protected readonly protectedItem = computed(
    () =>
      this.row().reprompt !== CipherRepromptType.None ||
      (this.full() != null && this.full()!.reprompt !== CipherRepromptType.None),
  );
  protected readonly visibleCipher = computed(() => {
    const cipher = this.full();
    if (
      !cipher ||
      cipher.id !== this.row().id ||
      this.failed() ||
      (this.row().viewPassword === false && cipher.viewPassword) ||
      (this.row().edit === false && cipher.edit) ||
      cipher.isDeleted ||
      cipher.isArchived ||
      cipher.decryptionFailure ||
      (this.protectedItem() && !this.authorized())
    ) {
      return undefined;
    }
    return cipher;
  });
  private readonly viewedId = computed(() => this.visibleCipher()?.id);
  constructor() {
    effect(() => {
      const id = this.viewedId();
      if (id) {
        void this.events.collect(
          EventType.Cipher_ClientViewed,
          id,
          false,
          untracked(this.visibleCipher)?.organizationId,
        );
      }
    });
  }
  protected async openProtected() {
    const row = this.row();
    if (this.failed()) {
      DecryptionFailureDialogComponent.open(this.dialog, { cipherIds: [row.id as CipherId] });
      return;
    }
    // Require the stricter of list and full-view policy if a sync lands between their emissions.
    const key = this.itemKey();
    const check = row.reprompt !== CipherRepromptType.None ? row : this.full();
    if (check && (await this.reprompt.passwordRepromptCheck(check)) && !this.destroy.destroyed) {
      this.grant.set(key);
    }
  }
}
