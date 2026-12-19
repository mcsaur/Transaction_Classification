import { AppearancePicker } from "@/components/appearance-picker";

export function SettingsPage() {
  return (
    <section
      aria-labelledby="appearance"
      className="rounded-lg border bg-card p-6"
    >
      <h2 id="appearance" className="mb-5 text-xl font-semibold">
        Appearance
      </h2>
      <AppearancePicker />
    </section>
  );
}
