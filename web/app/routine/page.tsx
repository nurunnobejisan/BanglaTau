import type { Metadata } from "next";
import RoutineTracker from "@/components/RoutineTracker";

export const metadata: Metadata = {
  title: "Daily Routine Tracker — BanglaTau",
  description:
    "A private, local-only daily routine tracker for real contributions, reviews, LinkedIn practice, and reflection.",
};

export default function RoutinePage() {
  return <RoutineTracker />;
}
