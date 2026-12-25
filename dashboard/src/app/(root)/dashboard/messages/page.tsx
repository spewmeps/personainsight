import { redirect } from "next/navigation";

export default async function Page({
  searchParams,
}: {
  searchParams: Promise<{ uid?: string }>;
}) {
  const { uid } = await searchParams;
  const query =
    typeof uid === "string" && uid ? "?" + new URLSearchParams({ uid }) : "";
  redirect("/dashboard/requests" + query);
}
