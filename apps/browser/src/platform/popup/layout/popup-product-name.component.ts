import { ChangeDetectionStrategy, Component } from "@angular/core";

@Component({
  selector: "popup-product-name",
  changeDetection: ChangeDetectionStrategy.OnPush,
  host: { class: "tw-inline-flex tw-items-center tw-gap-2 tw-font-semibold tw-whitespace-nowrap" },
  template: `<img src="../images/icon32.png" width="22" height="22" alt="" />Vault Popup`,
})
export class PopupProductNameComponent {}
