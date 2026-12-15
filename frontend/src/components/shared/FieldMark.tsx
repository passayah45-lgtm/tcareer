/** Describe the active action's requirement without adding a validation rule. */
export function FieldMark({required}: {required: boolean}) {
  return required
    ? <span className="field-mark-required" aria-hidden="true" />
    : <span className="field-mark-optional"> (Optional)</span>;
}

export function RequiredFieldsKey() {
  return <p className="required-fields-key"><span aria-hidden="true">*</span> Required fields</p>;
}
