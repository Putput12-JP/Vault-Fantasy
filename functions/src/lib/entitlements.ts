// ═══════════════════════════════════════════════════════════════
// Entitlement model: one place that says who gets what.
// ═══════════════════════════════════════════════════════════════
// Pure logic, no Firebase imports, so it can be unit-tested and mirrored on
// the client (auth/vault-entitlements.js carries the same matrix for UI only;
// the server and the Firestore rules are the real gate).

export const PRODUCTS = ["football", "nba", "sharp"] as const;
export type Product = (typeof PRODUCTS)[number];

/** free: baseline. pass: one or more products by grant. all: every product. */
export const TIERS = ["free", "pass", "all"] as const;
export type Tier = (typeof TIERS)[number];

/** Products every account has, even on the free tier. Football was open to
 *  every signed-in user before tiers existed; NBA joined it by owner decision
 *  (2026-12-07). Sharp Money stays admin-only until a tier or grant says otherwise. */
export const FREE_PRODUCTS: readonly Product[] = ["football", "nba"];

/** The only account that can become admin. Compared against a VERIFIED email. */
export const ADMIN_EMAIL = "jacob12putman@gmail.com";

export interface EntitlementDoc {
  tier: Tier;
  /** Products granted on top of the tier (used by "pass"). */
  products: Product[];
  updatedAt?: number;
  updatedBy?: string;
}

export interface Effective {
  tier: Tier | "admin";
  admin: boolean;
  products: Product[];
  /** Model track record, ledgers and wallet data. Admin only. */
  trackRecord: boolean;
}

export const isProduct = (v: unknown): v is Product =>
  typeof v === "string" && (PRODUCTS as readonly string[]).includes(v);

export const isTier = (v: unknown): v is Tier =>
  typeof v === "string" && (TIERS as readonly string[]).includes(v);

export function isAdminIdentity(email: unknown, emailVerified: unknown): boolean {
  return (
    emailVerified === true &&
    typeof email === "string" &&
    email.trim().toLowerCase() === ADMIN_EMAIL
  );
}

/** Coerce whatever is stored into a safe doc. Unknown input becomes "free". */
export function normalizeDoc(raw: unknown): EntitlementDoc {
  const r = (raw && typeof raw === "object" ? raw : {}) as Record<string, unknown>;
  const tier = isTier(r.tier) ? r.tier : "free";
  const products = Array.isArray(r.products) ? r.products.filter(isProduct) : [];
  return { tier, products: Array.from(new Set(products)) };
}

/** What an account can actually use. `admin` comes from the verified claim, never from the doc. */
export function effective(raw: unknown, admin: boolean): Effective {
  if (admin) {
    return { tier: "admin", admin: true, products: [...PRODUCTS], trackRecord: true };
  }
  const doc = normalizeDoc(raw);
  const set = new Set<Product>(FREE_PRODUCTS);
  if (doc.tier === "all") PRODUCTS.forEach((p) => set.add(p));
  if (doc.tier === "pass") doc.products.forEach((p) => set.add(p));
  return {
    tier: doc.tier,
    admin: false,
    products: PRODUCTS.filter((p) => set.has(p)),
    trackRecord: false,
  };
}
