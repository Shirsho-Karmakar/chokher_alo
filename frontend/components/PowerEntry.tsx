import { useRef, useState, type FormEvent } from "react";
import { ApiError, submitManualPowers, uploadPrescription } from "@/lib/api";
import type { Prescription } from "@/lib/api-types";
import LensArtwork from "./LensArtwork";

function validationMessages(value: unknown): string[] {
  if (!value || typeof value !== "object") return [];
  if ("message" in value && typeof value.message === "string") return [value.message];
  return Object.values(value).flatMap(validationMessages);
}

export default function PowerEntry({ multifocal = false, onSaved }: {
  multifocal?: boolean;
  onSaved: (prescription: Prescription) => void;
}) {
  const [mode, setMode] = useState<"manual" | "upload" | null>(null);
  const [busy, setBusy] = useState(false);
  const saving = useRef(false);
  const [errors, setErrors] = useState<string[]>([]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (saving.current || !mode) return;
    const data = new FormData(event.currentTarget);
    if (multifocal) data.set("lens_type", "multifocal");
    saving.current = true;
    setBusy(true);
    setErrors([]);
    try {
      const prescription = await (mode === "manual" ? submitManualPowers(data) : uploadPrescription(data));
      onSaved(prescription);
    } catch (error) {
      const details = error instanceof ApiError ? validationMessages(error.details) : [];
      setErrors([error instanceof Error ? error.message : "Could not save your powers.", ...new Set(details)]);
    } finally {
      saving.current = false;
      setBusy(false);
    }
  }

  return <div className="power-entry">
    <div className="power-methods" aria-label="How would you like to add power?">
      <button type="button" className={`choice-button ${mode === "manual" ? "selected" : ""}`} aria-pressed={mode === "manual"} disabled={busy} onClick={() => { setMode("manual"); setErrors([]); }}><span className="power-method-art"><LensArtwork kind="manual"/></span><div><strong>Enter power manually</strong><span>Enter the values for your right and left eye.</span></div></button>
      <button type="button" className={`choice-button ${mode === "upload" ? "selected" : ""}`} aria-pressed={mode === "upload"} disabled={busy} onClick={() => { setMode("upload"); setErrors([]); }}><span className="power-method-art"><LensArtwork kind="upload"/></span><div><strong>Upload prescription</strong><span>Our team will read it and enter the powers for you.</span></div></button>
    </div>
    {mode && <form key={mode} onSubmit={submit} className="power-entry-form">
      {mode === "manual" ? <>
        <p className="helper">Copy the values from your prescription, including + or − signs. Enter 0 for sphere if there is no spherical power. Leave cylinder blank if there is no cylindrical power. Our team will review your entries.</p>
        <div className="power-eye-grid">{(["right", "left"] as const).map(eye => <fieldset key={eye}>
          <legend>{eye === "right" ? "Right eye (OD)" : "Left eye (OS)"}</legend>
          <div className="field"><label htmlFor={`${eye}-sphere`}>Sphere (SPH)</label><input id={`${eye}-sphere`} name={`${eye}-sphere`} type="number" step="0.01" required placeholder="e.g. -1.25" /></div>
          <div className="field"><label htmlFor={`${eye}-cylinder`}>Cylinder (CYL)</label><input id={`${eye}-cylinder`} name={`${eye}-cylinder`} type="number" step="0.01" placeholder="If prescribed" /></div>
          <div className="field"><label htmlFor={`${eye}-axis`}>Axis (0–180°)</label><input id={`${eye}-axis`} name={`${eye}-axis`} type="number" min="0" max="180" step="1" placeholder="Required with cylinder" /></div>
          {multifocal && <div className="field"><label htmlFor={`${eye}-add_power`}>ADD power</label><input id={`${eye}-add_power`} name={`${eye}-add_power`} type="number" step="0.01" required placeholder="e.g. +2.00" /></div>}
          <div className="field"><label htmlFor={`${eye}-distance_pd_mm`}>Distance PD for this eye (mm, optional)</label><input id={`${eye}-distance_pd_mm`} name={`${eye}-distance_pd_mm`} type="number" min="0.01" step="0.01" placeholder="e.g. 31.5" /></div>
          {multifocal && <div className="field"><label htmlFor={`${eye}-near_pd_mm`}>Near PD for this eye (mm, optional)</label><input id={`${eye}-near_pd_mm`} name={`${eye}-near_pd_mm`} type="number" min="0.01" step="0.01" /></div>}
        </fieldset>)}</div>
      </> : <div className="upload-drop">
        <label htmlFor="lens-prescription-file"><strong>Prescription image or PDF</strong></label>
        <p className="helper">Upload a clear image showing both eyes. Our team will enter and check the powers.</p>
        <input id="lens-prescription-file" type="file" name="prescription_file" accept=".jpg,.jpeg,.png,.webp,.pdf" required />
        <small>JPG, PNG, WebP or PDF · Up to 10 MB</small>
      </div>}
      <div className="field"><label htmlFor="power-notes">Notes (optional)</label><textarea id="power-notes" name="customer_notes" placeholder="Anything our optical team should know?" /></div>
      {errors.length > 0 && <div className="form-message" role="alert">{errors.map((error, index) => <p key={index}>{error}</p>)}</div>}
      <button className="btn primary" disabled={busy} aria-busy={busy} type="submit">{busy ? "Submitting…" : mode === "manual" ? "Submit powers for review" : "Upload for team review"}</button>
    </form>}
  </div>;
}
