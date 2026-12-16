import { DiscoveryNotice } from "@/components/shared/DiscoveryNotice";

export default function MissingCourse() {
  return <DiscoveryNotice message="We couldn't find the course you're looking for." back="/courses" label="Browse courses" />;
}
