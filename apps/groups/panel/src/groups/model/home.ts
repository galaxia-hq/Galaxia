// What Groups works out of the home: the home's rules (@galaxia/ui/home/*), the same as the Sidebar's list --
//
//   keys        an app's instance as an item ("app:<id>")
//   tree        each group's folders (home.folders), and the folders groups are kept in (gatherer_folders: GF)
//   status      an actor's, as the list puts it in a group of its rows (groupOf): closed and saved are "shut"; an app's
//               own agent's role (roleOf)
//   groups      hidden or not, named, placed in another's folder, an actor on its own, the coordinator agents
//   tasks       what moves whole (home.tasks), an actor as named
export { APP, appItem, isApp } from "@galaxia/ui/home/keys";
export * from "@galaxia/ui/home/tree";
export * from "@galaxia/ui/home/status";
export type { RowGroup as Group } from "@galaxia/ui/home/status";
export * from "@galaxia/ui/home/groups";
export * from "@galaxia/ui/home/tasks";
