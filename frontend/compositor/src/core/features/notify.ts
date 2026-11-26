// What comes to want the reader (features/notify/): what the other features ask of it -- one of an app's notifications
// opened, as a click on it opens it.

export interface Notify {
  /** the notification `which` (its id, or its key) of instance `id` of group `g` opened: the app's panel shown and
   * handed where it said (notify.ts's openNotice); refused (not_found) where the home has none such open */
  openNotice(g: string, id: string, which: string): Promise<void>;
}

export const notify = {} as Notify;
