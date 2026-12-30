import { AppearancePicker } from "@/components/appearance-picker";
import { TargetList } from "@/components/target-list";

export function SettingsPage() {
  return (
    <>
      <section
        aria-labelledby="appearance"
        className="rounded-lg border bg-card p-6"
      >
        <h2 id="appearance" className="mb-5 text-xl font-semibold">
          Appearance
        </h2>
        <AppearancePicker />
      </section>
      <section
        aria-labelledby="budget-programs"
        className="flex flex-col gap-4"
      >
        <h2 id="budget-programs" className="text-xl font-semibold">
          Budget programs
        </h2>
        <TargetList />
      </section>
    </>
  );
}
