// Django's rendered BoundField and required_css_class remain authoritative.
(() => {
  function mark(root) {
    for (const field of root.querySelectorAll("form input,form textarea,form select")) {
      if (["hidden","submit","button","reset"].includes(field.type) || field.disabled || field.closest(".empty-form, .actions")) continue;
      for (const label of field.labels || []) {
        if (label.querySelector("[data-field-indicator]") || label.classList.contains("vCheckboxLabel") && !field.required) continue;
        const required=field.required || label.classList.contains("required");
        if (!required && !field.closest(".form-row")) continue;
        const indicator=document.createElement("span");
        indicator.dataset.fieldIndicator="";
        indicator.className=required?"tc-field-required":"tc-field-optional";
        indicator.textContent=required?" *":" (Optional)";
        if(required){
          indicator.setAttribute("aria-hidden","true");
          if(!field.required) field.setAttribute("aria-required","true");
          if(!field.form.querySelector(".tc-fields-key")){
            const key=document.createElement("p"),star=document.createElement("b");
            key.className="tc-fields-key";star.textContent="*";star.setAttribute("aria-hidden","true");
            key.append(star," Required fields");field.form.prepend(key);
          }
        }
        label.append(indicator);
      }
    }
  }
  // Do not change formset submission rules or clear Django's server errors.
  const nativeErrors = new WeakMap();
  document.addEventListener("invalid", event => {
    const field = event.target;
    if (!field.id || !field.form || !field.validationMessage) return;
    let error = nativeErrors.get(field);
    if (!error) {
      error = document.createElement("div");
      error.id = field.id + "-client-error";
      error.className = "tc-client-error";
      field.after(error);
      nativeErrors.set(field, error);
      const ids = (field.getAttribute("aria-describedby") || "").split(/\s+/).filter(Boolean);
      field.setAttribute("aria-describedby", [...ids, error.id].join(" "));
    }
    field.setAttribute("aria-invalid", "true");
    error.textContent = field.validationMessage;
  }, true);
  function update(event) {
    const field = event.target, error = nativeErrors.get(field);
    if (!error) return;
    if (!field.validity.valid) { error.textContent = field.validationMessage; return; }
    const ids = field.getAttribute("aria-describedby").split(/\s+/).filter(id => id && id !== error.id);
    if (ids.length) field.setAttribute("aria-describedby", ids.join(" "));
    else field.removeAttribute("aria-describedby");
    if (!field.closest(".errors") && !field.previousElementSibling?.classList.contains("errorlist")) field.removeAttribute("aria-invalid");
    error.remove();
    nativeErrors.delete(field);
  }
  document.addEventListener("input", update);
  document.addEventListener("change", update);
  mark(document);
  document.addEventListener("formset:added",e=>mark(e.target));
  const invalid=document.querySelector(".form-row.errors :is(input:not([type=hidden]),select,textarea):not([disabled])");
  if(invalid){invalid.setAttribute("aria-invalid","true");invalid.focus();}
})();
