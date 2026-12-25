import { redirect } from "next/navigation";

// Preserve bookmarks from the standalone archive.
export default async function Page({
  searchParams,
}: {
  searchParams: Promise<{ uid?: string }>;
}) {
  const { uid } = await searchParams;
  const query =
    typeof uid === "string" && uid ? "?" + new URLSearchParams({ uid }) : "";
  redirect("/dashboard/overview" + query);
}
