// ═══════════════════════════════════════════════════════════════
// getRecord({ name }) -> { name, updated, data }      ADMIN ONLY
// ═══════════════════════════════════════════════════════════════
// Serves a private track-record dataset from Cloud Storage. The admin check is
// the verified custom claim on the token, same as the other admin callables.
// An allowlist (lib/record.ts) means a caller can never name another object.

import { onCall, HttpsError } from "firebase-functions/v2/https";
import { getStorage } from "firebase-admin/storage";
import { ENFORCE_APP_CHECK, MAX_INSTANCES } from "./config";
import { isRecordName, recordPath } from "./lib/record";

export const getRecord = onCall(
  { enforceAppCheck: ENFORCE_APP_CHECK, maxInstances: MAX_INSTANCES, memory: "512MiB" },
  async (request) => {
    if (!request.auth?.uid) throw new HttpsError("unauthenticated", "Sign in first.");
    if (request.auth.token?.admin !== true) throw new HttpsError("permission-denied", "Admin only.");
    const name = (request.data as { name?: unknown } | undefined)?.name;
    if (!isRecordName(name)) throw new HttpsError("invalid-argument", "Unknown dataset.");
    const file = getStorage().bucket().file(recordPath(name));
    const [exists] = await file.exists();
    if (!exists) throw new HttpsError("not-found", "Not published yet.");
    const [meta] = await file.getMetadata();
    const [buf] = await file.download();
    return { name, updated: meta.updated ?? null, data: JSON.parse(buf.toString("utf8")) };
  }
);
