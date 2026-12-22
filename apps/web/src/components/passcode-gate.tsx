import { useState } from "react";

interface PasscodeGateProps {
  title: string;
  error?: string;
  onSubmit: (passcode: string) => void;
}

/** The passcode form that guards the seller and admin pages. */
export const PasscodeGate = ({ title, error, onSubmit }: PasscodeGateProps) => {
  const [value, setValue] = useState("");

  return (
    <main className="mx-auto flex min-h-full w-full max-w-md flex-col justify-center gap-4 p-6">
      <h1 className="text-2xl font-semibold">{title}</h1>
      <form
        className="flex flex-col gap-3"
        onSubmit={(event) => {
          event.preventDefault();
          onSubmit(value.trim());
        }}
      >
        <label className="flex flex-col gap-1 text-sm">
          Passcode
          <input
            type="password"
            value={value}
            onChange={(event) => setValue(event.target.value)}
            autoFocus
            autoComplete="off"
            className="rounded border border-gray-400 p-3 text-base"
          />
        </label>
        {error !== undefined && error !== "" && (
          <p role="alert" className="text-sm text-red-700">
            {error}
          </p>
        )}
        <button type="submit" className="rounded bg-blue-600 p-3 font-medium text-white">
          Unlock
        </button>
      </form>
    </main>
  );
};
