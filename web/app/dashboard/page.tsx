import { redirect } from "next/navigation";
import { auth, googleConfigured } from "@/auth";
import Dashboard from "./Dashboard";

export default async function DashboardPage({
  searchParams,
}: {
  searchParams: Promise<{ demo?: string }>;
}) {
  const session = await auth();
  const params = await searchParams;
  const demo = params.demo === "1" && !googleConfigured;
  if (!session?.user && !demo) redirect("/login");

  return (
    <Dashboard
      demo={!session?.user}
      user={{
        name: session?.user?.name || "Demo Student",
        email: session?.user?.email || "demo@prospect.local",
        image: session?.user?.image || "",
      }}
    />
  );
}
