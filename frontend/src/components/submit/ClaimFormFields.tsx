export interface ClaimFormValues {
  claim_id: string;
  policy_number: string;
  incident_date: string;
  location: string;
  description: string;
  claimed_amount: string; // kept as string in the form, parsed to number on submit
  damage_type_claimed: string;
}

interface ClaimFormFieldsProps {
  values: ClaimFormValues;
  onChange: (values: ClaimFormValues) => void;
}

export function ClaimFormFields({ values, onChange }: ClaimFormFieldsProps) {
  function set<K extends keyof ClaimFormValues>(key: K, value: ClaimFormValues[K]) {
    onChange({ ...values, [key]: value });
  }

  return (
    <fieldset className="field-group">
      <legend>Claim details</legend>

      <div className="form-grid-2">
        <label className="field">
          Claim ID
          <input
            className="input"
            value={values.claim_id}
            onChange={(e) => set("claim_id", e.target.value)}
            required
          />
        </label>

        <label className="field">
          Policy number
          <input
            className="input"
            value={values.policy_number}
            onChange={(e) => set("policy_number", e.target.value)}
            required
          />
        </label>
      </div>

      <div className="form-grid-2">
        <label className="field">
          Incident date
          <input
            className="input"
            type="date"
            value={values.incident_date}
            onChange={(e) => set("incident_date", e.target.value)}
            required
          />
        </label>

        <label className="field">
          Location
          <input
            className="input"
            value={values.location}
            onChange={(e) => set("location", e.target.value)}
            required
          />
        </label>
      </div>

      <label className="field">
        Description
        <textarea
          className="textarea"
          value={values.description}
          onChange={(e) => set("description", e.target.value)}
          required
        />
      </label>

      <div className="form-grid-2">
        <label className="field">
          Claimed amount <span className="field-hint">(context only, not a valuation)</span>
          <input
            className="input"
            type="number"
            value={values.claimed_amount}
            onChange={(e) => set("claimed_amount", e.target.value)}
          />
        </label>

        <label className="field">
          Damage type claimed
          <input
            className="input"
            value={values.damage_type_claimed}
            onChange={(e) => set("damage_type_claimed", e.target.value)}
            placeholder="e.g. dent"
          />
        </label>
      </div>
    </fieldset>
  );
}

export function emptyClaimFormValues(): ClaimFormValues {
  return {
    claim_id: crypto.randomUUID(),
    policy_number: "",
    incident_date: "",
    location: "",
    description: "",
    claimed_amount: "",
    damage_type_claimed: "",
  };
}

export function isClaimFormValid(values: ClaimFormValues): boolean {
  return (
    values.claim_id.trim() !== "" &&
    values.policy_number.trim() !== "" &&
    values.incident_date.trim() !== "" &&
    values.location.trim() !== "" &&
    values.description.trim() !== ""
  );
}
