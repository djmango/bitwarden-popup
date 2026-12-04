import { AsyncPipe } from "@angular/common";
import { ChangeDetectionStrategy, Component, inject, signal } from "@angular/core";
import { RouterLink } from "@angular/router";
import { map, of } from "rxjs";

import { IconButtonModule, MenuModule, PopoverModule } from "@bitwarden/components";
import { CredentialGeneratorComponent } from "@bitwarden/generator-components";
import { I18nPipe } from "@bitwarden/ui-common";

import { TabsV2Component } from "../../../popup/tabs-v2.component";

/** The vault toolbar replaces the bottom tabs. Use the same policy-filtered destinations. */
@Component({
  selector: "popup-vault-tools",
  imports: [
    AsyncPipe,
    I18nPipe,
    IconButtonModule,
    MenuModule,
    PopoverModule,
    CredentialGeneratorComponent,
    RouterLink,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
  host: { class: "tw-inline-flex tw-items-center" },
  template: `
    <button
      type="button"
      bitIconButton="bwi-key"
      [label]="'passwordGenerator' | i18n"
      [bitPopoverTriggerFor]="generator"
      position="below-end"
      (popoverOpenChange)="generatorOpen.set($event)"
    ></button>
    <bit-popover #generator [title]="'generator' | i18n">
      @if (generatorOpen()) {
        <div
          class="tw-w-[min(18rem,calc(100vw-5rem))] tw-max-h-[min(21rem,calc(100vh-11rem))] tw-overflow-auto tw-overscroll-contain tw-px-0.5"
        >
          <tools-credential-generator />
          <a routerLink="/generator-history">{{ "generatorHistory" | i18n }}</a>
        </div>
      }
    </bit-popover>
    @if (destinations$ | async; as destinations) {
      @if (destinations.length) {
        <button
          type="button"
          bitIconButton="bwi-more-horizontal"
          [label]="'more' | i18n"
          [bitMenuTriggerFor]="menu"
        ></button>
        <bit-menu #menu>
          @for (item of destinations; track item.page) {
            <button type="button" bitMenuItem [routerLink]="item.page">
              {{ item.label | i18n }}
            </button>
          }
        </bit-menu>
      }
    }
  `,
})
export class PopupVaultToolsComponent {
  protected readonly generatorOpen = signal(false);

  protected readonly destinations$ = (
    inject(TabsV2Component, { optional: true })?.navButtons$ ?? of([])
  ).pipe(
    map((items) => items.filter((item) => item.label !== "vault" && item.label !== "generator")),
  );
}
