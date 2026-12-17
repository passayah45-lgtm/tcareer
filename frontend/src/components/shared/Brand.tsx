import Image from "next/image";
import styles from "./Brand.module.css";

export function Brand() {
  return (
    <span className={styles.brand}>
      <span className={styles.mark}>
        <Image src="/brand/tcareer.png" alt="" width={1536} height={1024} unoptimized loading="eager" />
      </span>
      T-Career
    </span>
  );
}
