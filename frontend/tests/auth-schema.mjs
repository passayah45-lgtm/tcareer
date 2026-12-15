import assert from "node:assert/strict";
import test from "node:test";
import { zodResolver } from "@hookform/resolvers/zod";
import { loginSchema, registerSchema } from "../src/lib/validations/auth.schema.ts";

const sample = { full_name: "Sample Student", email: "learner@example.test", password: "TestPass123!", password_confirm: "TestPass123!" };
const resolveForm = zodResolver(registerSchema);
const options = { fields: {}, shouldUseNativeValidation: false };

test("the resolver emits the student default and preserves permitted roles", async () => {
  assert.deepEqual(await resolveForm(sample, {}, options), { values: { ...sample, role: "student" }, errors: {} });
  for (const role of ["student", "instructor", "mentor", "recruiter"]) {
    assert.equal(registerSchema.parse({ ...sample, role }).role, role);
  }
  assert.equal(registerSchema.safeParse({ ...sample, role: "platform_admin" }).success, false);
});

test("field errors keep their messages and paths without submitted values", async () => {
  for (const [key, value, message] of [
    ["email", "not-an-email", "Enter a valid email address"],
    ["password", "short", "Password must be at least 8 characters"],
    ["password_confirm", "different", "Passwords do not match"],
    ["full_name", "A", "Name must be at least 2 characters"],
  ]) {
    const result = await resolveForm({ ...sample, [key]: value }, {}, options);
    assert.deepEqual(result.values, {});
    assert.equal(result.errors[key].message, message);
  }
  const result = loginSchema.safeParse({ email: "", password: "" });
  assert.equal(result.success, false);
  assert.ok(result.error.issues.some(issue => issue.path[0] === "password" && issue.message === "Password is required"));
  assert.deepEqual(loginSchema.parse(sample), { email: sample.email, password: sample.password });
});
