import { useQuery } from "@tanstack/react-query";
import { Link, createFileRoute } from "@tanstack/react-router";
import QRCode from "qrcode";
import { useEffect, useState } from "react";

import { downloadCsv, getAdminOverview, getAdminReservations } from "@/api/client";
import { PasscodeGate } from "@/components/passcode-gate";

const STORAGE_KEY = "admin-passcode";

/** The organizer's page: occupancy, warnings, CSV export and the seller QR codes to print. */
const AdminPage = () => {
  const [passcode, setPasscode] = useState<string | null>(null);
  const [gateError, setGateError] = useState("");
  const [qrCodes, setQrCodes] = useState<Record<string, string>>({});
  const [exportError, setExportError] = useState("");

  useEffect(() => {
    const stored = sessionStorage.getItem(STORAGE_KEY) ?? "";
    if (stored === "") {
      setPasscode("");
      return;
    }
    getAdminOverview(stored)
      .then(() => setPasscode(stored))
      .catch(() => {
        sessionStorage.removeItem(STORAGE_KEY);
        setPasscode("");
        setGateError("That passcode was not accepted.");
      });
  }, []);

  const overviewQuery = useQuery({
    queryKey: ["admin-overview"],
    queryFn: () => getAdminOverview(passcode ?? ""),
    enabled: passcode !== null && passcode !== "",
  });

  const reservationsQuery = useQuery({
    queryKey: ["admin-reservations"],
    queryFn: () => getAdminReservations(passcode ?? ""),
    refetchInterval: 5000,
    enabled: passcode !== null && passcode !== "",
  });

  const overview = overviewQuery.data;

  useEffect(() => {
    if (overview === undefined) {
      return;
    }
    let cancelled = false;
    Promise.all(
      overview.seller_passcodes.map(async (code) => {
        const url = `${window.location.origin}/seller?passcode=${encodeURIComponent(code)}`;
        const dataUrl = await QRCode.toDataURL(url, { width: 240, margin: 1 });
        return [code, dataUrl] as const;
      })
    ).then((entries) => {
      if (!cancelled) {
        setQrCodes(Object.fromEntries(entries));
      }
    });
    return () => {
      cancelled = true;
    };
  }, [overview]);

  const unlock = (code: string) => {
    getAdminOverview(code)
      .then(() => {
        sessionStorage.setItem(STORAGE_KEY, code);
        setPasscode(code);
        setGateError("");
      })
      .catch(() => setGateError("That passcode was not accepted."));
  };

  if (passcode === null) {
    return <main className="p-6 text-gray-600">Loading…</main>;
  }

  if (passcode === "") {
    return <PasscodeGate title="Admin sign-in" error={gateError} onSubmit={unlock} />;
  }

  const reservations = reservationsQuery.data ?? [];

  return (
    <main className="mx-auto flex w-full max-w-5xl flex-col gap-6 p-4">
      <header className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-2xl font-semibold">Organizer</h1>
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

      {overview !== undefined && (
        <section className="flex flex-col gap-2 rounded border border-gray-300 p-4">
          <h2 className="text-lg font-semibold">{overview.event}</h2>
          <p className="text-sm">
            {overview.reserved_seats} reserved · {overview.free_seats} free · {overview.total_seats} total
          </p>
          {overview.warnings.length > 0 && (
            <ul className="rounded bg-amber-100 p-3 text-sm text-amber-900">
              {overview.warnings.map((warning) => (
                <li key={warning}>{warning}</li>
              ))}
            </ul>
          )}
          <button
            type="button"
            className="mt-2 w-fit rounded bg-blue-600 px-4 py-2 text-white"
            onClick={() => {
              setExportError("");
              downloadCsv(passcode).catch((error: Error) => setExportError(error.message));
            }}
          >
            Export CSV
          </button>
          {exportError !== "" && (
            <p role="alert" className="text-sm text-red-700">
              {exportError}
            </p>
          )}
        </section>
      )}

      {overview !== undefined && overview.seller_passcodes.length > 0 && (
        <section className="flex flex-col gap-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-lg font-semibold">Seller QR codes</h2>
            <button
              type="button"
              onClick={() => window.print()}
              className="rounded border border-gray-400 px-4 py-2 text-sm"
            >
              Print
            </button>
          </div>
          <p className="text-sm text-gray-600">
            Print one code per seller. Scanning it opens the seller page signed in with that passcode.
          </p>
          <div className="flex flex-wrap gap-4">
            {overview.seller_passcodes.map((code, index) => (
              <figure key={code} className="flex flex-col items-center gap-1 rounded border border-gray-300 p-3">
                {qrCodes[code] !== undefined ? (
                  <img src={qrCodes[code]} alt={`QR code for seller ${index + 1}`} className="h-40 w-40" />
                ) : (
                  <div className="h-40 w-40 animate-pulse bg-gray-200" />
                )}
                <figcaption className="text-xs text-gray-600">
                  Seller {index + 1} · {code}
                </figcaption>
              </figure>
            ))}
          </div>
        </section>
      )}

      <section className="flex flex-col gap-3">
        <h2 className="text-lg font-semibold">All reservations</h2>
        {reservations.length === 0 && <p className="text-sm text-gray-600">No reservations yet.</p>}
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-gray-300">
                <th className="p-2">#</th>
                <th className="p-2">Status</th>
                <th className="p-2">Customer</th>
                <th className="p-2">Seller</th>
                <th className="p-2">Seats / tickets</th>
                <th className="p-2">Created</th>
              </tr>
            </thead>
            <tbody>
              {reservations.map((reservation) => (
                <tr key={reservation.id} className="border-b border-gray-200 align-top">
                  <td className="p-2">{reservation.id}</td>
                  <td className="p-2">{reservation.status}</td>
                  <td className="p-2">{reservation.customer_name}</td>
                  <td className="p-2">{reservation.seller_name}</td>
                  <td className="p-2">
                    {reservation.seats.map((seat) => (
                      <div key={seat.seat_id}>
                        {seat.seat_id} — {seat.ticket_number}
                        {seat.status === "cancelled" ? " (cancelled)" : ""}
                      </div>
                    ))}
                  </td>
                  <td className="p-2">{new Date(reservation.created_at).toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </main>
  );
};

export const Route = createFileRoute("/admin")({
  component: AdminPage,
});
