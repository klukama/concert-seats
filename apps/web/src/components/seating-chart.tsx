import { useState } from "react";

import type { ChartOut } from "@/api/generated/types.gen";

interface SeatingChartProps {
  chart: ChartOut;
  /** Seat ids currently picked by a seller; makes free seats tappable. */
  selected?: ReadonlySet<string>;
  onToggleSeat?: (seatId: string) => void;
}

const ZOOM_STEPS = [0.5, 0.75, 1, 1.25, 1.5, 2];
const DEFAULT_ZOOM_INDEX = 2; // 100%
const BASE_SEAT_PX = 32;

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
 * The venue chart as ONE pannable, zoomable map (the Eventim pattern): every section and row
 * lives inside a single scroll viewport, so panning moves the whole venue together and seats
 * stay aligned across rows. Row and section labels are sticky, so they stay visible while
 * panning. Zoom scales the whole map — small for the overview, large for comfortable tapping.
 * Sizes are computed from the zoom factor (no CSS transforms), so scrollbars stay correct.
 */
export const SeatingChart = ({ chart, selected, onToggleSeat }: SeatingChartProps) => {
  const [zoomIndex, setZoomIndex] = useState(DEFAULT_ZOOM_INDEX);
  const zoom = ZOOM_STEPS[zoomIndex] ?? 1;
  const selectable = onToggleSeat !== undefined;

  const seatPx = Math.round(BASE_SEAT_PX * zoom);
  const gapPx = Math.max(2, Math.round(4 * zoom));
  const aislePx = Math.round(24 * zoom);
  const accessAislePx = Math.round(40 * zoom);
  const labelPx = Math.round(26 * zoom);
  const seatFontPx = Math.max(9, Math.round(10 * zoom));
  const labelFontPx = Math.max(10, Math.round(12 * zoom));

  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-center justify-end gap-1" role="group" aria-label="Chart zoom">
        <button
          type="button"
          aria-label="Zoom out"
          disabled={zoomIndex === 0}
          onClick={() => setZoomIndex((index) => Math.max(0, index - 1))}
          className="h-10 w-10 rounded border border-gray-400 text-lg disabled:opacity-40"
        >
          −
        </button>
        <span className="w-12 text-center text-xs text-gray-600">{Math.round(zoom * 100)}%</span>
        <button
          type="button"
          aria-label="Zoom in"
          disabled={zoomIndex === ZOOM_STEPS.length - 1}
          onClick={() => setZoomIndex((index) => Math.min(ZOOM_STEPS.length - 1, index + 1))}
          className="h-10 w-10 rounded border border-gray-400 text-lg disabled:opacity-40"
        >
          +
        </button>
        <button
          type="button"
          aria-label="Reset zoom"
          onClick={() => setZoomIndex(DEFAULT_ZOOM_INDEX)}
          className="h-10 rounded border border-gray-400 px-3 text-xs"
        >
          Reset
        </button>
      </div>

      <div
        data-testid="chart-viewport"
        className="max-h-[70vh] overflow-auto overscroll-contain rounded border border-gray-200 bg-gray-50"
      >
        <div className="flex w-max min-w-full flex-col gap-4 p-3">
          {chart.sections.map((section) => (
            <section key={section.id} className="flex flex-col gap-1">
              <h2
                className="sticky left-0 z-10 w-fit bg-gray-50 pr-2 font-semibold"
                style={{ fontSize: labelFontPx + 2 }}
              >
                {section.name}
              </h2>
              <div className="flex flex-col" style={{ gap: gapPx }}>
                {section.rows.map((row) => (
                  <div key={row.id} className="flex items-center" style={{ gap: gapPx }}>
                    <span
                      className="sticky left-0 z-10 flex-none bg-gray-50 text-center text-gray-500"
                      style={{ width: labelPx, fontSize: labelFontPx }}
                    >
                      {row.id}
                    </span>
                    <div className="flex" style={{ gap: gapPx }}>
                      {row.blocks.map((block, blockIndex) =>
                        block.kind === "seats" ? (
                          <div key={blockIndex} className="flex" style={{ gap: gapPx }}>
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
                                  className={`flex-none touch-manipulation select-none rounded border leading-none ${seatClass(seat.status, isSelected, selectable && !reserved)}`}
                                  style={{
                                    width: seatPx,
                                    height: seatPx,
                                    fontSize: seatFontPx,
                                  }}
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
                            className={
                              block.kind === "access_aisle"
                                ? "flex-none border-x border-dashed border-gray-300"
                                : "flex-none"
                            }
                            style={{
                              width: block.kind === "aisle" ? aislePx : accessAislePx,
                            }}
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
      </div>
      <p className="text-xs text-gray-500">
        Drag to pan the whole map · use + and − to zoom · row numbers stay pinned on the left.
      </p>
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
