import { useQuery } from "@tanstack/react-query";
import { Link, createFileRoute } from "@tanstack/react-router";

import { getChart } from "@/api/client";
import { ChartLegend, SeatingChart } from "@/components/seating-chart";

const chartQuery = () => ({
  queryKey: ["chart"],
  queryFn: () => getChart(),
  refetchInterval: 5000,
});

/** The public page: live free/reserved status for every seat, no passcode needed. */
const ChartPage = () => {
  const { data: chart, isPending, isError, error } = useQuery(chartQuery());

  return (
    <main className="mx-auto flex w-full max-w-5xl flex-col gap-4 p-4">
      <header className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-2xl font-semibold">{chart?.event ?? "Seating chart"}</h1>
          {chart !== undefined && (
            <p className="text-sm text-gray-600">
              {chart.total_seats - chart.reserved_seats} of {chart.total_seats} seats free
            </p>
          )}
        </div>
        <nav className="flex gap-3 text-sm">
          <Link to="/seller" className="text-blue-700 underline">
            Seller
          </Link>
          <Link to="/admin" className="text-blue-700 underline">
            Admin
          </Link>
        </nav>
      </header>

      <ChartLegend />

      {isPending && <p className="text-gray-600">Loading the seating chart…</p>}
      {isError && (
        <p role="alert" className="text-red-700">
          {error.message}
        </p>
      )}
      {chart !== undefined && <SeatingChart chart={chart} />}
    </main>
  );
};

export const Route = createFileRoute("/")({
  component: ChartPage,
});
