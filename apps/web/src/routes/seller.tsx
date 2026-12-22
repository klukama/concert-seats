import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, createFileRoute } from "@tanstack/react-router";
import { useEffect, useRef, useState } from "react";

import {
  cancelReservation,
  createReservation,
  getChart,
  getSellerReservations,
  updateReservation,
} from "@/api/client";
import type { ReservationOut } from "@/api/generated/types.gen";
import { PasscodeGate } from "@/components/passcode-gate";
import { ChartLegend, SeatingChart } from "@/components/seating-chart";

const STORAGE_KEY = "seller-passcode";

const inputClass = "w-full rounded border border-gray-400 p-2 text-base";

/** The seller's page: pick free seats, take the cash, record one ticket number per seat. */
const SellerPage = () => {
  const queryClient = useQueryClient();
  // null: still checking the browser for a stored passcode; "": locked; otherwise unlocked.
  const [passcode, setPasscode] = useState<string | null>(null);
  const [gateError, setGateError] = useState("");

  const [selected, setSelected] = useState<ReadonlySet<string>>(new Set());
  const [tickets, setTickets] = useState<Record<string, string>>({});
  const [sellerName, setSellerName] = useState("");
  const [customerName, setCustomerName] = useState("");
  const [formError, setFormError] = useState("");
  const [notice, setNotice] = useState("");

  const [editing, setEditing] = useState<ReservationOut | null>(null);
  const [editSellerName, setEditSellerName] = useState("");
  const [editCustomerName, setEditCustomerName] = useState("");
  const [editTickets, setEditTickets] = useState<Record<string, string>>({});
  const formRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    const fromUrl = new URLSearchParams(window.location.search).get("passcode");
    const candidate = fromUrl ?? sessionStorage.getItem(STORAGE_KEY) ?? "";
    if (fromUrl !== null && fromUrl !== "") {
      sessionStorage.setItem(STORAGE_KEY, fromUrl);
    }
    if (candidate === "") {
      setPasscode("");
      return;
    }
    getSellerReservations(candidate)
      .then(() => setPasscode(candidate))
      .catch(() => {
        sessionStorage.removeItem(STORAGE_KEY);
        setPasscode("");
        setGateError("That passcode was not accepted. Ask the organizer for yours.");
      });
  }, []);

  const chartQuery = useQuery({
    queryKey: ["chart"],
    queryFn: () => getChart(),
    refetchInterval: 5000,
    enabled: passcode !== null && passcode !== "",
  });

  const reservationsQuery = useQuery({
    queryKey: ["seller-reservations"],
    queryFn: () => getSellerReservations(passcode ?? ""),
    refetchInterval: 5000,
    enabled: passcode !== null && passcode !== "",
  });

  const refresh = async () => {
    await queryClient.invalidateQueries({ queryKey: ["chart"] });
    await queryClient.invalidateQueries({ queryKey: ["seller-reservations"] });
  };

  const createMutation = useMutation({
    mutationFn: () =>
      createReservation(passcode ?? "", {
        seller_name: sellerName.trim(),
        customer_name: customerName.trim(),
        seats: [...selected].map((seatId) => ({
          seat_id: seatId,
          ticket_number: (tickets[seatId] ?? "").trim(),
        })),
      }),
    onSuccess: async (reservation) => {
      setSelected(new Set());
      setTickets({});
      setCustomerName("");
      setFormError("");
      setNotice(
        `Reservation ${reservation.id} saved: ${reservation.seats.length} seat(s) for ${reservation.customer_name}.`
      );
      await refresh();
    },
    onError: (error: Error) => {
      setNotice("");
      setFormError(error.message);
    },
  });

  const updateMutation = useMutation({
    mutationFn: (reservation: ReservationOut) =>
      updateReservation(passcode ?? "", reservation.id, {
        seller_name: editSellerName.trim(),
        customer_name: editCustomerName.trim(),
        tickets: reservation.seats.map((seat) => ({
          seat_id: seat.seat_id,
          ticket_number: (editTickets[seat.seat_id] ?? "").trim(),
        })),
      }),
    onSuccess: async () => {
      setEditing(null);
      setFormError("");
      setNotice("Reservation updated.");
      await refresh();
    },
    onError: (error: Error) => setFormError(error.message),
  });

  const cancelMutation = useMutation({
    mutationFn: (reservation: ReservationOut) => cancelReservation(passcode ?? "", reservation.id),
    onSuccess: async () => {
      setNotice("Reservation cancelled; its seats are free again.");
      await refresh();
    },
    onError: (error: Error) => setFormError(error.message),
  });

  const unlock = (code: string) => {
    getSellerReservations(code)
      .then(() => {
        sessionStorage.setItem(STORAGE_KEY, code);
        setPasscode(code);
        setGateError("");
      })
      .catch(() => setGateError("That passcode was not accepted. Ask the organizer for yours."));
  };

  const toggleSeat = (seatId: string) => {
    setNotice("");
    setFormError("");
    setSelected((previous) => {
      const next = new Set(previous);
      if (next.has(seatId)) {
        next.delete(seatId);
      } else {
        next.add(seatId);
      }
      return next;
    });
    setTickets((previous) => {
      const next = { ...previous };
      if (selected.has(seatId)) {
        delete next[seatId];
      } else {
        next[seatId] = previous[seatId] ?? "";
      }
      return next;
    });
  };

  const submitCreate = () => {
    if (sellerName.trim() === "" || customerName.trim() === "") {
      setFormError("Enter both the seller name and the customer name.");
      return;
    }
    if (selected.size === 0) {
      setFormError("Tap one or more free seats on the chart first.");
      return;
    }
    const missing = [...selected].filter((seatId) => (tickets[seatId] ?? "").trim() === "");
    if (missing.length > 0) {
      setFormError(`Enter a ticket number for every selected seat: ${missing.join(", ")}.`);
      return;
    }
    createMutation.mutate();
  };

  const startEdit = (reservation: ReservationOut) => {
    setEditing(reservation);
    setEditSellerName(reservation.seller_name);
    setEditCustomerName(reservation.customer_name);
    setEditTickets(
      Object.fromEntries(reservation.seats.map((seat) => [seat.seat_id, seat.ticket_number]))
    );
    setFormError("");
    setNotice("");
  };

  if (passcode === null) {
    return <main className="p-6 text-gray-600">Loading…</main>;
  }

  if (passcode === "") {
    return <PasscodeGate title="Seller sign-in" error={gateError} onSubmit={unlock} />;
  }

  const chart = chartQuery.data;
  const reservations = reservationsQuery.data ?? [];

  return (
    <main
      className={`mx-auto flex w-full max-w-5xl flex-col gap-6 p-4 ${selected.size > 0 ? "pb-28" : ""}`}
    >
      <header className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-2xl font-semibold">Sell tickets</h1>
        <nav className="flex gap-3 text-sm">
          <Link to="/" className="text-blue-700 underline">
            Public chart
          </Link>
          <button
            type="button"
            className="text-blue-700 underline"
            onClick={() => {
              sessionStorage.removeItem(STORAGE_KEY);
              setPasscode("");
            }}
          >
            Sign out
          </button>
        </nav>
      </header>

      {notice !== "" && <p className="rounded bg-emerald-100 p-3 text-sm text-emerald-900">{notice}</p>}
      {formError !== "" && (
        <p role="alert" className="rounded bg-red-100 p-3 text-sm text-red-900">
          {formError}
        </p>
      )}

      <section className="flex flex-col gap-2">
        <h2 className="text-lg font-semibold">1. Tap the seats the customer buys</h2>
        <ChartLegend withSelected />
        {chart !== undefined ? (
          <SeatingChart chart={chart} selected={selected} onToggleSeat={toggleSeat} />
        ) : (
          <p className="text-gray-600">Loading the seating chart…</p>
        )}
      </section>

      <section
        ref={formRef}
        className="flex scroll-mt-4 flex-col gap-3 rounded border border-gray-300 p-4"
      >
        <h2 className="text-lg font-semibold">2. Enter the sale once</h2>
        <label className="flex flex-col gap-1 text-sm">
          Your name (seller)
          <input
            value={sellerName}
            onChange={(event) => setSellerName(event.target.value)}
            className={inputClass}
            autoComplete="off"
          />
        </label>
        <label className="flex flex-col gap-1 text-sm">
          Customer name
          <input
            value={customerName}
            onChange={(event) => setCustomerName(event.target.value)}
            className={inputClass}
            autoComplete="off"
          />
        </label>
        {selected.size > 0 && (
          <div className="flex flex-col gap-2">
            <h3 className="text-sm font-medium">Ticket number for each seat</h3>
            {[...selected].map((seatId) => (
              <label
                key={seatId}
                className="flex flex-col gap-1 text-sm sm:flex-row sm:items-center sm:gap-2"
              >
                <span className="flex-none text-xs text-gray-600 sm:w-32 sm:text-sm">{seatId}</span>
                <input
                  value={tickets[seatId] ?? ""}
                  onChange={(event) =>
                    setTickets((previous) => ({ ...previous, [seatId]: event.target.value }))
                  }
                  placeholder="Ticket no."
                  className={inputClass}
                  autoComplete="off"
                />
              </label>
            ))}
          </div>
        )}
        <button
          type="button"
          onClick={submitCreate}
          disabled={createMutation.isPending}
          className="rounded bg-blue-600 p-3 font-medium text-white disabled:bg-gray-400"
        >
          {createMutation.isPending ? "Saving…" : `Reserve ${selected.size} seat(s)`}
        </button>
      </section>

      <section className="flex flex-col gap-3">
        <h2 className="text-lg font-semibold">Reservations</h2>
        {reservations.length === 0 && <p className="text-sm text-gray-600">No active reservations yet.</p>}
        {reservations.map((reservation) => (
          <article key={reservation.id} className="flex flex-col gap-2 rounded border border-gray-300 p-3">
            {editing?.id === reservation.id ? (
              <div className="flex flex-col gap-2">
                <label className="flex flex-col gap-1 text-sm">
                  Seller name
                  <input
                    value={editSellerName}
                    onChange={(event) => setEditSellerName(event.target.value)}
                    className={inputClass}
                  />
                </label>
                <label className="flex flex-col gap-1 text-sm">
                  Customer name
                  <input
                    value={editCustomerName}
                    onChange={(event) => setEditCustomerName(event.target.value)}
                    className={inputClass}
                  />
                </label>
                {reservation.seats.map((seat) => (
                  <label
                    key={seat.seat_id}
                    className="flex flex-col gap-1 text-sm sm:flex-row sm:items-center sm:gap-2"
                  >
                    <span className="flex-none text-xs text-gray-600 sm:w-32 sm:text-sm">
                      {seat.seat_id}
                    </span>
                    <input
                      value={editTickets[seat.seat_id] ?? ""}
                      onChange={(event) =>
                        setEditTickets((previous) => ({
                          ...previous,
                          [seat.seat_id]: event.target.value,
                        }))
                      }
                      className={inputClass}
                    />
                  </label>
                ))}
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => updateMutation.mutate(reservation)}
                    disabled={updateMutation.isPending}
                    className="rounded bg-blue-600 px-4 py-2 text-white disabled:bg-gray-400"
                  >
                    Save
                  </button>
                  <button
                    type="button"
                    onClick={() => setEditing(null)}
                    className="rounded border border-gray-400 px-4 py-2"
                  >
                    Cancel edit
                  </button>
                </div>
              </div>
            ) : (
              <>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="font-medium">
                    #{reservation.id} · {reservation.customer_name}
                  </p>
                  <p className="text-xs text-gray-500">
                    sold by {reservation.seller_name} ·{" "}
                    {new Date(reservation.created_at).toLocaleString()}
                  </p>
                </div>
                <ul className="text-sm">
                  {reservation.seats.map((seat) => (
                    <li key={seat.seat_id}>
                      {seat.seat_id} — ticket {seat.ticket_number}
                    </li>
                  ))}
                </ul>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => startEdit(reservation)}
                    className="rounded border border-gray-400 px-3 py-1 text-sm"
                  >
                    Edit
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      if (window.confirm(`Cancel reservation #${reservation.id} for ${reservation.customer_name}?`)) {
                        cancelMutation.mutate(reservation);
                      }
                    }}
                    className="rounded border border-red-400 px-3 py-1 text-sm text-red-700"
                  >
                    Cancel reservation
                  </button>
                </div>
              </>
            )}
          </article>
        ))}
      </section>

      {selected.size > 0 && (
        <div className="fixed inset-x-0 bottom-0 z-20 border-t border-gray-300 bg-white p-3 shadow-lg">
          <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-2">
            <span className="text-sm font-medium">
              {selected.size} seat{selected.size === 1 ? "" : "s"} selected
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => {
                  setSelected(new Set());
                  setTickets({});
                }}
                className="rounded border border-gray-400 px-3 py-2 text-sm"
              >
                Clear
              </button>
              <button
                type="button"
                onClick={() =>
                  formRef.current?.scrollIntoView({ behavior: "smooth", block: "start" })
                }
                className="rounded bg-blue-600 px-4 py-2 text-sm font-medium text-white"
              >
                Enter sale details ↓
              </button>
            </div>
          </div>
        </div>
      )}
    </main>
  );
};

export const Route = createFileRoute("/seller")({
  component: SellerPage,
});
