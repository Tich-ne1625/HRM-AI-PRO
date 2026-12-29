import { AIHub } from "../../../features/ai/hub";

export default async function AIReportsPage({
  searchParams,
}: {
  searchParams: Promise<{ tab?: string }>;
}) {
  const params = await searchParams;
  return <AIHub initialTab={params.tab} />;
}
