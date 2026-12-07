// ═══════════════════════════════════════════════════════════════
// Entitlement callables.
// ═══════════════════════════════════════════════════════════════
//
//   getEntitlements()                          -> Effective   (any signed-in user)
//   claimAdmin()                               -> { admin }   (only the owner's verified email)
//   setEntitlements({ email|uid, tier, products }) -> doc     (admin only)
//
// Entitlements live in entitlements/{uid}, which clients can read (own doc)
// but never write. They are deliberately NOT stored in users/{uid}: that doc
// is owner-writable, so a tier kept there could be self-granted.

import { onCall, HttpsError } from "firebase-functions/v2/https";
import { getAuth } from "firebase-admin/auth";
import { db } from "./lib/firebase";
import { ENFORCE_APP_CHECK, MAX_INSTANCES } from "./config";
import {
  ADMIN_EMAIL,
  Effective,
  effective,
  isAdminIdentity,
  isProduct,
  isTier,
  normalizeDoc,
} from "./lib/entitlements";

const OPTS = { enforceAppCheck: ENFORCE_APP_CHECK, maxInstances: MAX_INSTANCES };
export const ENTITLEMENTS_COLLECTION = "entitlements"; // entitlements/{uid}

function uidOf(request: { auth?: { uid?: string } }): string {
  const uid = request.auth?.uid;
  if (!uid) throw new HttpsError("unauthenticated", "Sign in first.");
  return uid;
}

/** Admin comes from the custom claim on the verified token, never from client input. */
function isAdminToken(request: { auth?: { token?: Record<string, unknown> } }): boolean {
  return request.auth?.token?.admin === true;
}

/** getEntitlements() — what this account can use. Creates a free doc on first call. */
export const getEntitlements = onCall(OPTS, async (request): Promise<Effective> => {
  const uid = uidOf(request);
  const ref = db.collection(ENTITLEMENTS_COLLECTION).doc(uid);
  const snap = await ref.get();
  if (!snap.exists) {
    await ref.set({ tier: "free", products: [], updatedAt: Date.now(), updatedBy: "system" });
  }
  return effective(snap.exists ? snap.data() : null, isAdminToken(request));
});

/**
 * claimAdmin() — grant the admin custom claim to the owner account.
 * Server decides: the caller's token must carry the verified owner email.
 * Anyone else gets permission-denied. After success the client must force a
 * token refresh (getIdToken(true)) to see the claim.
 */
export const claimAdmin = onCall(OPTS, async (request) => {
  const uid = uidOf(request);
  const t = (request.auth?.token ?? {}) as Record<string, unknown>;
  if (!isAdminIdentity(t.email, t.email_verified)) {
    throw new HttpsError("permission-denied", "Not an admin account.");
  }
  if (t.admin !== true) {
    const user = await getAuth().getUser(uid);
    await getAuth().setCustomUserClaims(uid, { ...(user.customClaims ?? {}), admin: true });
  }
  return { admin: true, email: ADMIN_EMAIL };
});

/** setEntitlements({ email | uid, tier, products }) — admin only. */
export const setEntitlements = onCall(OPTS, async (request) => {
  const callerUid = uidOf(request);
  if (!isAdminToken(request)) throw new HttpsError("permission-denied", "Admin only.");

  const data = (request.data ?? {}) as Record<string, unknown>;
  if (!isTier(data.tier)) throw new HttpsError("invalid-argument", "tier must be free, pass or all.");
  const products = Array.isArray(data.products) ? data.products : [];
  if (!products.every(isProduct)) throw new HttpsError("invalid-argument", "Unknown product.");

  let targetUid = typeof data.uid === "string" ? data.uid : "";
  if (!targetUid && typeof data.email === "string") {
    try {
      targetUid = (await getAuth().getUserByEmail(data.email.trim())).uid;
    } catch {
      throw new HttpsError("not-found", "No account with that email.");
    }
  }
  if (!targetUid) throw new HttpsError("invalid-argument", "uid or email is required.");

  const doc = { ...normalizeDoc({ tier: data.tier, products }), updatedAt: Date.now(), updatedBy: callerUid };
  await db.collection(ENTITLEMENTS_COLLECTION).doc(targetUid).set(doc);
  return { uid: targetUid, ...doc };
});
