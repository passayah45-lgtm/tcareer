"use client";

import { useEffect, useId, useRef } from "react";
import styles from "./AnimatedTCareerLogo.module.css";

// Keep the official mark's 1536 x 1024 coordinate system, cropped around its optical centre.
const viewBox = "363 100 810 810";
const letterT = "M618 395H909V483H883C877 448 861 432 830 432H805V551Q805 585 842 585V607H692V585Q728 585 728 551V432H699C666 432 651 447 644 483H618Z";
const word = [
  "M653 602L652 627H645C641 611 633 603 618 603C599 603 590 620 590 644C590 667 600 681 619 681C632 681 641 675 646 660L654 663L648 684C639 689 629 692 615 692C581 692 560 674 560 645C560 615 584 594 616 594C631 594 641 597 653 602Z",
  "M700 651V643Q700 631 690 631Q683 631 683 638C683 652 665 651 665 641C665 631 677 623 695 623C713 623 721 630 721 645V677Q721 685 728 680L731 685Q725 694 713 694Q702 694 700 684C680 702 660 692 660 677Q660 659 700 651ZM699 659Q682 663 682 674C682 682 692 684 699 677Z",
  "M734 629L761 623Q764 622 764 626V639Q773 624 782 624C799 624 798 648 785 648C779 648 778 641 773 641Q769 641 765 648V678Q765 686 775 686V693H735V686Q743 686 743 678V643Q743 635 734 635Z",
  "M816 658C817 673 825 680 837 680Q848 680 854 670L859 674Q850 694 829 694C808 694 795 680 795 660C795 639 810 624 829 624Q859 624 857 657ZM816 650L837 649Q837 631 827 631Q818 631 816 650Z",
];

function Artwork({ id }: { id: string }) {
  return (
    <svg width="0" height="0" className={styles.definitions}>
      <defs>
        <linearGradient id={id+"ink"} x2=".3" y2="1">
          <stop stopColor="#042265"/><stop offset=".43" stopColor="#00348e"/><stop offset="1" stopColor="#00216a"/>
        </linearGradient>
        <linearGradient id={id+"gold"} x1="0" y1=".2" x2=".9" y2=".9">
          <stop stopColor="#eb8a00"/><stop offset=".16" stopColor="#ffbe00"/><stop offset=".5" stopColor="#ffcf0a"/>
          <stop offset=".87" stopColor="#f9a400"/><stop offset="1" stopColor="#ffc000"/>
        </linearGradient>
        <linearGradient id={id+"paper"}>
          <stop stopColor="#f5f6f9"/><stop offset=".17" stopColor="white"/><stop offset=".8" stopColor="white"/>
          <stop offset=".97" stopColor="#fafafa"/><stop offset="1" stopColor="#e0e4eb"/>
        </linearGradient>
        <linearGradient id={id+"crown"} x2="0" y2="1">
          <stop stopColor="#000f3f"/><stop offset=".62" stopColor="#001d5b"/><stop offset="1" stopColor="#0546a9"/>
        </linearGradient>
        <radialGradient id={id+"royal"} cx=".42" cy="1" r=".88">
          <stop stopColor="#0062ef"/><stop offset=".65" stopColor="#003eae"/><stop offset="1" stopColor="#002d83"/>
        </radialGradient>
        <radialGradient id={id+"knot"} cx=".35" cy=".25" r=".8">
          <stop stopColor="#fff375"/><stop offset=".55" stopColor="#ffcd00"/><stop offset="1" stopColor="#ef8e00"/>
        </radialGradient>
        <path id={id+"cover"} d="M769 852Q744 852 727 832C680 781 516 789 445 811Q420 816 421 792L438 453Q439 433 466 427L769 413Z"/>
        <path id={id+"leaf"} d="M769 821Q764 821 757 814C703 756 554 754 455 780Q450 781 450 776L465 427L491 421L492 400Q492 390 504 387C579 368 694 404 769 434Z"/>
        <g id={id+"page"}>
          <use href={"#"+id+"cover"} y="11" fill="#001443"/>
          <use href={"#"+id+"cover"} fill={"url(#"+id+"ink)"}/>
          <use href={"#"+id+"leaf"} y="5" fill="#bf7200"/>
          <use href={"#"+id+"leaf"} fill={"url(#"+id+"gold)"}/>
          <path fill="white" d="M486 422L492 421L482 742C601 699 726 744 769 798V811C701 735 568 728 474 755Z"/>
          <path fill={"url(#"+id+"paper)"} d="M512 404C586 381 687 425 769 447V801C739 733 620 684 505 719Z"/>
        </g>
        <path id={id+"T"} d={letterT}/>
        {word.map((d,i) => <path id={id+i} key={i} d={d} fillRule="evenodd"/>)}
        <path id={id+"top"} d="M522 293L761 168Q767 165 774 168L1015 286Q1025 292 1013 296L770 374L523 302Q512 299 522 293Z"/>
        <linearGradient id={id+"glint"}>
          <stop stopColor="white" stopOpacity="0"/><stop offset=".52" stopColor="white" stopOpacity=".24"/>
          <stop offset="1" stopColor="white" stopOpacity="0"/>
        </linearGradient>
        <clipPath id={id+"polish"}>
          <use href={"#"+id+"top"}/>
          <use href={"#"+id+"T"}/>
          <use href={"#"+id+"leaf"}/><use href={"#"+id+"leaf"} transform="translate(1536 0) scale(-1 1)"/>
        </clipPath>
      </defs>
    </svg>
  );
}

export function AnimatedTCareerLogo() {
  const ref = useRef<HTMLDivElement>(null);
  const id = useId().replace(/:/g, "") + "-mark-";

  useEffect(() => {
    const node = ref.current;
    if (!node) return;
    if (!window.IntersectionObserver || !window.CSS?.supports("transform-style", "preserve-3d")
        || !node.getAnimations || !window.SVGUseElement) {
      node.dataset.static = "";
      return;
    }
    // A browser can support transforms but have animation or SVG instancing disabled.
    const page = node.querySelector("use[href$='-mark-page']");
    if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches &&
        (!node.getAnimations({ subtree: true }).length || !page?.getBoundingClientRect().width)) {
      node.dataset.static = "";
      return;
    }
    // The mobile layout puts the mark below the form. Start only when it can be seen.
    let visible = false;
    const sync = () => node.toggleAttribute("data-running", visible && !document.hidden);
    const observer = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      sync();
    });
    observer.observe(node);
    document.addEventListener("visibilitychange", sync);
    return () => {
      observer.disconnect();
      document.removeEventListener("visibilitychange", sync);
    };
  }, []);

  return (
    <div className={styles.stage} ref={ref} aria-hidden="true">
      <Artwork id={id} />
      <div className={styles.shadow} />
      <div className={styles.model}>
        <div className={styles.book}>
          <svg viewBox={viewBox} className={styles.left}><use href={"#"+id+"page"}/></svg>
          <svg viewBox={viewBox} className={styles.right}>
            <use href={"#"+id+"page"} transform="translate(1536 0) scale(-1 1)"/>
          </svg>
        </div>
        <svg viewBox={viewBox} className={styles.initial}>
          <use href={"#"+id+"T"} y="7" fill="#001548"/>
          <use href={"#"+id+"T"} fill={"url(#"+id+"ink)"}/>
        </svg>
        <svg viewBox={viewBox} className={styles.career}>
          {[0,1,2,3,3,2].map((glyph,i) => (
            <g key={i} style={{animationDelay: (2200 + i * 114) + "ms"}}>
              <g transform={i===4 ? "translate(68 0)" : i===5 ? "translate(195 -1)" : undefined}>
                <use href={"#"+id+glyph} y="3" fill="#001747"/>
                <use href={"#"+id+glyph} fill={"url(#"+id+"ink)"}/>
              </g>
            </g>
          ))}
        </svg>
        <svg viewBox={viewBox} className={styles.cap}>
          <path fill="#001a54" d="M517 299L519 310L599 344L928 341L1017 305L1020 291L770 369Z"/>
          <path fill={"url(#"+id+"crown)"} d="M598 319L927 320V426Q856 382 768 414Q668 381 598 426Z"/>
          <path fill="#bb7000" d="M598 423Q675 374 768 410Q863 377 927 422V432Q863 386 768 418Q675 383 598 433Z"/>
          <path fill={"url(#"+id+"gold)"} d="M598 414Q663 362 768 396Q856 363 927 413V428Q863 383 768 415Q675 380 598 429Z"/>
          <use href={"#"+id+"top"} y="3" fill="#31a3ff"/>
          <use href={"#"+id+"top"} fill={"url(#"+id+"royal)"}/>
          <path fill="none" stroke="#001741" opacity=".42" strokeWidth="20" d="M780 270L914 305Q939 312 940 340"/>
          <path fill="none" stroke="#ffcc00" strokeWidth="16" d="M780 265L914 299Q942 306 942 335V443"/>
          <ellipse cx="779" cy="269" rx="24" ry="17" fill="#b56a00"/>
          <ellipse cx="779" cy="266" rx="24" ry="17" fill="#ffda08"/>
          <g className={styles.tassel}>
            <path fill={"url(#"+id+"gold)"} d="M932 454Q914 494 911 551Q911 563 928 561Q943 568 958 561Q976 562 975 550Q971 493 954 454Z"/>
            <path fill="#a95b00" d="M928 561Q931 506 938 474L934 563ZM954 563L948 475Q957 508 959 561Z"/>
            <circle cx="943" cy="445" r="18" fill="#c47200"/>
            <circle cx="943" cy="441" r="19" fill={"url(#"+id+"knot)"}/>
          </g>
        </svg>
        <svg viewBox={viewBox} className={styles.reflection}>
          <g clipPath={"url(#"+id+"polish)"}>
            <path fill={"url(#"+id+"glint)"} d="M0 100H180L520 860H340Z"/>
          </g>
        </svg>
      </div>
    </div>
  );
}
