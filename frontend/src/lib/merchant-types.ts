import type { Payee } from "@/lib/api";

export type MerchantType = NonNullable<Payee["merchant_type"]>;

/** What sort of store a payee can be. A new type without a name does not compile. */
export const MERCHANT_TYPE_NAMES: Record<MerchantType, string> = {
  groceries: "Groceries",
  convenience_store: "Convenience store",
  restaurant: "Restaurant (sit-down)",
  fast_food: "Fast food",
  cafe: "Café",
  liquor_store: "Liquor store",
  cannabis_store: "Cannabis store",
  gas_station: "Gas station",
  car_service: "Car repair, parts and washing",
  parking_and_tolls: "Parking and tolls",
  public_transport: "Public transport and taxi",
  drugstore: "Drugstore",
  health_care: "Health care",
  beauty_supplies: "Beauty supplies",
  personal_care: "Hair and personal care",
  clothing: "Clothing and shoes",
  hardware_store: "Hardware and garden",
  furniture: "Furniture and household",
  electronics: "Electronics",
  books_and_hobbies: "Books, toys and hobbies",
  sports: "Sports and fitness",
  pet_store: "Pet supplies",
  department_store: "Department store",
  online_store: "Online store",
  travel: "Hotels and travel",
  entertainment: "Entertainment",
  subscriptions: "Software, streaming and other subscriptions",
  utilities: "Utilities, phone and internet",
  insurance_and_finance: "Insurance and finance",
};

/** All types by name, because the list is long. */
export const MERCHANT_TYPES = (
  Object.entries(MERCHANT_TYPE_NAMES) as [MerchantType, string][]
).sort(([, one], [, other]) => one.localeCompare(other, "en"));

/** The program saves no merchant type for the other kinds. */
export function canHaveMerchantType(kind: Payee["kind"]): boolean {
  return ["merchant", "payment_service", "other"].includes(kind);
}
