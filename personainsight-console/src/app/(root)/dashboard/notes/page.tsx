import { redirect } from "next/navigation";
import Console from "../components/site-console";

export default async function Page({
  searchParams,
}: {
  searchParams: Promise<{
    uid?: string;
    user?: string;
    analysis?: string;
    section?: string;
  }>;
}) {
  const { uid, user, analysis, section } = await searchParams;
  if (analysis === "1" && section !== "memory") {
    const query = new URLSearchParams();
    if (typeof uid === "string") query.set("uid", uid);
    else if (typeof user === "string") query.set("user", user);
    redirect("/dashboard/insights" + (query.size ? "?" + query : ""));
  }
  return <Console view="notes" />;
}
