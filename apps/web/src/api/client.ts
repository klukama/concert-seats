import {
  adminListReservations,
  adminOverview,
  publicChart,
  sellerCancelReservation,
  sellerCreateReservation,
  sellerListReservations,
  sellerUpdateReservation,
} from "./generated/sdk.gen";
import type {
  CreateReservationRequest,
  UpdateReservationRequest,
} from "./generated/types.gen";
import { unwrap } from "./unwrap";

const passcodeHeaders = (passcode: string) => ({ "X-Passcode": passcode });

export const getChart = () => unwrap(publicChart({ throwOnError: true }));

export const getSellerReservations = (passcode: string) =>
  unwrap(sellerListReservations({ throwOnError: true, headers: passcodeHeaders(passcode) }));

export const createReservation = (passcode: string, body: CreateReservationRequest) =>
  unwrap(
    sellerCreateReservation({ throwOnError: true, headers: passcodeHeaders(passcode), body })
  );

export const updateReservation = (
  passcode: string,
  reservationId: number,
  body: UpdateReservationRequest
) =>
  unwrap(
    sellerUpdateReservation({
      throwOnError: true,
      headers: passcodeHeaders(passcode),
      path: { reservation_id: reservationId },
      body,
    })
  );

export const cancelReservation = (passcode: string, reservationId: number) =>
  unwrap(
    sellerCancelReservation({
      throwOnError: true,
      headers: passcodeHeaders(passcode),
      path: { reservation_id: reservationId },
    })
  );

export const getAdminOverview = (passcode: string) =>
  unwrap(adminOverview({ throwOnError: true, headers: passcodeHeaders(passcode) }));

export const getAdminReservations = (passcode: string) =>
  unwrap(adminListReservations({ throwOnError: true, headers: passcodeHeaders(passcode) }));

/** The CSV export downloads a file, so it goes through fetch directly rather than the JSON SDK. */
export const downloadCsv = async (passcode: string): Promise<void> => {
  const response = await fetch("api/admin/export", {
    headers: passcodeHeaders(passcode),
  });
  if (!response.ok) {
    throw new Error(`Export failed (${response.status}). Check the admin passcode.`);
  }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = "reservations.csv";
  link.click();
  URL.revokeObjectURL(url);
};
