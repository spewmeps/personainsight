import { Suspense } from "react";
import KnowledgeView from "../components/knowledge-view";

export default function Page() {
  return (
    <Suspense fallback={<p>正在加载个人全景…</p>}>
      <KnowledgeView level="source" overview />
    </Suspense>
  );
}
