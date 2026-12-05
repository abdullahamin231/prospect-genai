import { redirect } from "next/navigation";
import { auth, googleConfigured } from "@/auth";
import Dashboard from "./Dashboard";

export default async function DashboardPage() {
  const session = await auth();
  const demo = !googleConfigured && !session?.user;
  if (!session?.user && !demo) redirect("/login");

  return (
    <Dashboard
      demo={!session?.user}
      authEnabled={googleConfigured}
      user={{
        name: session?.user?.name || "Demo Student",
        email: session?.user?.email || "demo@prospect.local",
        image: session?.user?.image || "",
      }}
    />
  );
}
