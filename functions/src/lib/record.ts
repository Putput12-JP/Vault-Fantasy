// Private record datasets. Pure, so it can be unit tested.
// Objects live in the default Storage bucket under private-record/. Nothing
// else in the app reads that prefix; the only way to it is getRecord (admin).

/** The only names getRecord will serve. Add a name here when a dataset moves private. */
export const RECORD_NAMES = ["edge_scoreboard", "paper_ledger"] as const;
export type RecordName = (typeof RECORD_NAMES)[number];

export const isRecordName = (v: unknown): v is RecordName =>
  typeof v === "string" && (RECORD_NAMES as readonly string[]).includes(v);

export const recordPath = (name: RecordName): string => `private-record/${name}.json`;
