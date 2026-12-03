// What reader/ refuses: a caller's mistake, said as the Python server's ValueError was (a route's 400, a call's
// "invalid").
export class ReaderError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "ValueError";
  }
}
