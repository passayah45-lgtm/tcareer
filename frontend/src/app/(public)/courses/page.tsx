import {FieldMark} from "@/components/shared/FieldMark";
import { Navbar } from "@/components/layout/Navbar";
import { CourseCard } from "@/components/course/CourseCard";
import { discoverCourses } from "@/lib/api/public-discovery";
import { DiscoveryNotice } from "@/components/shared/DiscoveryNotice";
import Link from "next/link";

export const dynamic = "force-dynamic";

interface PageProps {
  searchParams: Promise<{ search?: string; level?: string }>;
}

export default async function CourseCatalogPage({ searchParams }: PageProps) {
  const filters = await searchParams;
  const activeLevel = typeof filters.level === "string" ? filters.level.toLowerCase() : undefined;
  const query = new URLSearchParams();
  if (activeLevel) query.set("level", activeLevel);
  if (typeof filters.search === "string" && filters.search) query.set("search", filters.search);
  const result = await discoverCourses(query);

  return (
    <>
      <Navbar />
      <main className="max-w-7xl mx-auto px-4 py-8">
        <div className="mb-8">
          <h1 className="text-3xl font-bold mb-2">Courses</h1>
          <p className="text-muted-foreground">
            Build skills with courses verified by industry experts.
          </p>
        </div>

        {/* Filters */}
        <form action="/courses" className="mb-4 flex flex-wrap items-end gap-2" role="search">
          <label className="grid gap-1 font-medium" htmlFor="course-search"><span>Search courses<FieldMark required={false}/></span><input aria-required={false} id="course-search" type="search" name="search" defaultValue={query.get("search") || ""}
              className="rounded-md border bg-background px-3 py-2" />
          </label>
          {activeLevel&&<input type="hidden" name="level" value={activeLevel}/>}
          <button className="btn-base btn-primary" type="submit">Search</button>
        </form>
        <div className="flex gap-3 mb-8 flex-wrap">
          {["All", "Beginner", "Intermediate", "Advanced"].map((level) => (
            <Link
              key={level}
              href={{pathname:"/courses",query:{...(query.get("search")?{search:query.get("search")}:{ }),...(level==="All"?{}:{level:level.toLowerCase()})}}}
              className={`px-4 py-1.5 rounded-full text-sm border transition-colors ${
                (level === "All" && !activeLevel) ||
                activeLevel === level.toLowerCase()
                  ? "bg-primary text-primary-foreground border-primary"
                  : "hover:bg-muted"
              }`}
            >
              {level}
            </Link>
          ))}
        </div>

        {result.kind !== "available" ? (
          <DiscoveryNotice restricted={result.kind === "restricted"}
            message="We couldn't load courses right now. Please try again."
            retry={"/courses?" + query} back="/" label="Home" />
        ) : result.courses.length === 0 ? (
          <div className="text-center py-16 text-muted-foreground">
            <p>{query.size ? "No courses match your search. Try different filters." : "There are no courses available yet."}</p>
            {query.size > 0 && <Link className="underline" href="/courses">Clear filters</Link>}
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6">
            {result.courses.map((course) => (
              <CourseCard key={course.id} course={course} />
            ))}
          </div>
        )}
      </main>
    </>
  );
}
