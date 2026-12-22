import type { ChartOut } from "@/api/generated/types.gen";

interface SeatingChartProps {
  chart: ChartOut;
  /** Seat ids currently picked by a seller; makes free seats tappable. */
  selected?: ReadonlySet<string>;
  onToggleSeat?: (seatId: string) => void;
}

const seatClass = (status: string, isSelected: boolean, selectable: boolean): string => {
  if (isSelected) {
    return "border-blue-600 bg-blue-500 text-white";
  }
  if (status === "reserved") {
    return "border-gray-300 bg-gray-300 text-gray-500";
  }
  return selectable
    ? "border-emerald-600 bg-white text-emerald-900 active:bg-emerald-100"
    : "border-emerald-600 bg-white text-emerald-900";
};

/**
 * The venue chart: sections, rows and seat blocks with aisle gaps, exactly as the config file
 * describes them. Rows scroll horizontally on narrow screens; seats stay tappable at 32px.
 */
export const SeatingChart = ({ chart, selected, onToggleSeat }: SeatingChartProps) => {
  const selectable = onToggleSeat !== undefined;

  return (
    <div className="flex flex-col gap-6">
      {chart.sections.map((section) => (
        <section key={section.id} className="flex flex-col gap-2">
          <h2 className="text-lg font-semibold">{section.name}</h2>
          <div className="flex flex-col gap-1">
            {section.rows.map((row) => (
              <div key={row.id} className="flex items-center gap-2">
                <span className="w-6 flex-none text-center text-xs text-gray-500">{row.id}</span>
                <div className="flex gap-1 overflow-x-auto py-1">
                  {row.blocks.map((block, blockIndex) =>
                    block.kind === "seats" ? (
                      <div key={blockIndex} className="flex flex-none gap-1">
                        {(block.seats ?? []).map((seat) => {
                          const isSelected = selected?.has(seat.id) ?? false;
                          const reserved = seat.status === "reserved";
                          return (
                            <button
                              key={seat.id}
                              type="button"
                              disabled={reserved || !selectable}
                              onClick={() => onToggleSeat?.(seat.id)}
                              title={seat.id}
                              aria-label={`Seat ${seat.id} ${seat.status}`}
                              className={`h-8 w-8 flex-none rounded border text-[10px] leading-none ${seatClass(seat.status, isSelected, selectable && !reserved)}`}
                            >
                              {seat.number}
                            </button>
                          );
                        })}
                      </div>
                    ) : (
                      <div
                        key={blockIndex}
                        aria-hidden="true"
                        className={`flex-none ${block.kind === "aisle" ? "w-6" : "w-10 border-x border-dashed border-gray-300"}`}
                      />
                    )
                  )}
                </div>
              </div>
            ))}
          </div>
        </section>
      ))}
    </div>
  );
};

export const ChartLegend = ({ withSelected = false }: { withSelected?: boolean }) => (
  <div className="flex flex-wrap gap-4 text-xs text-gray-600">
    <span className="flex items-center gap-1">
      <span className="inline-block h-4 w-4 rounded border border-emerald-600 bg-white" /> Free
    </span>
    <span className="flex items-center gap-1">
      <span className="inline-block h-4 w-4 rounded border border-gray-300 bg-gray-300" /> Reserved
    </span>
    {withSelected && (
      <span className="flex items-center gap-1">
        <span className="inline-block h-4 w-4 rounded border border-blue-600 bg-blue-500" /> Selected
      </span>
    )}
  </div>
);
