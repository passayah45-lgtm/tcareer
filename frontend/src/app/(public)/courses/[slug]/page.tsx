import { notFound } from "next/navigation";
import Link from "next/link";
import { PlayCircle, FileText, HelpCircle, Check, GraduationCap, Award, BookOpen } from "lucide-react";
import { Navbar } from "@/components/layout/Navbar";
import { formatPrice } from "@/lib/utils";
import { CourseLessonRows } from "@/components/course/CourseLessonRows";
import { EnrollButton } from "@/components/course/EnrollButton";
import { DiscoveryNotice } from "@/components/shared/DiscoveryNotice";
import { discoverCourse } from "@/lib/api/public-discovery";
import type { LessonType } from "@/types/course.types";

export const dynamic = "force-dynamic";

interface PageProps {
  params: Promise<{ slug: string }>;
  searchParams?: Promise<{ type?: string }>;
}

function LessonTypeIcon({ type }: { type: string }) {
  if (type === "video") return <PlayCircle className="w-4 h-4 text-primary" />;
  if (type === "quiz") return <HelpCircle className="w-4 h-4 text-orange-500" />;
  return <FileText className="w-4 h-4 text-muted-foreground" />;
}

const LESSON_TYPES: Array<{ type: LessonType; label: string }> = [
  { type: "video", label: "Video" },
  { type: "text", label: "Text" },
  { type: "quiz", label: "Quiz" },
];

export default async function CourseDetailPage({ params, searchParams }: PageProps) {
  const { slug } = await params;
  const query = await searchParams;
  const result = await discoverCourse(slug);
  if (result.kind === "missing") notFound();
  if (result.kind !== "available") return <><Navbar /><main>
    <DiscoveryNotice restricted={result.kind === "restricted"} message="We couldn't load this course right now. Please try again."
      retry={"/courses/" + encodeURIComponent(slug) + (typeof query?.type === "string" ? "?type=" + encodeURIComponent(query.type) : "")}
      back="/courses" label="Browse courses" />
  </main></>;
  const { course } = result;

  const lessons = course.lessons ?? [];
  const whatYouLearn = course.what_you_learn ?? [];
  const publishedLessons = lessons.filter((l) => l.is_published);
  const freePreviewLessons = publishedLessons.filter((l) => l.is_free_preview);
  const selectedType = LESSON_TYPES.some((item) => item.type === query?.type)
    ? (query?.type as LessonType)
    : "all";
  const visibleLessons =
    selectedType === "all"
      ? publishedLessons
      : publishedLessons.filter((lesson) => lesson.lesson_type === selectedType);

  return (
    <>
      <Navbar />
      <main className="max-w-6xl mx-auto px-4 py-8">
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">

          <div className="lg:col-span-2">
            <div className="mb-4">
              <span className="text-xs bg-primary/10 text-primary px-2 py-1 rounded-full capitalize">
                {course.level}
              </span>
            </div>
            <h1 className="text-3xl font-bold mb-3">{course.title}</h1>
            <p className="text-muted-foreground mb-4">{course.short_description}</p>

            <p className="flex items-center gap-2 text-sm text-muted-foreground mb-6">
              <GraduationCap aria-hidden size={18}/> Taught by{" "}
              <span className="text-foreground font-medium">
                {course.instructor?.full_name || course.instructor_name || "T-Career"}
              </span>
            </p>

            {whatYouLearn.length > 0 && (
              <div className="border-y py-4 mb-6">
                <h2 className="font-semibold mb-3">What you will learn</h2>
                <ul className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  {whatYouLearn.map((item, i) => (
                    <li key={i} className="text-sm flex gap-2">
                      <Check aria-hidden size={16} className="text-primary shrink-0"/>
                      {item}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            <div>
              <h2 className="font-semibold mb-3">
                Course content ({publishedLessons.length} {publishedLessons.length === 1 ? "lesson" : "lessons"})
              </h2>
              <div className="flex flex-wrap items-center gap-2 mb-3 px-1">
                <Link
                  href={`/courses/${course.slug}`}
                  className={`flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs transition-colors ${
                    selectedType === "all"
                      ? "border-primary bg-primary text-primary-foreground"
                      : "text-muted-foreground hover:border-primary hover:text-primary"
                  }`}
                >
                  All
                </Link>
                {LESSON_TYPES.map((item) => (
                  <Link
                    key={item.type}
                    href={`/courses/${course.slug}?type=${item.type}`}
                    className={`flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs transition-colors ${
                      selectedType === item.type
                        ? "border-primary bg-primary text-primary-foreground"
                        : "text-muted-foreground hover:border-primary hover:text-primary"
                    }`}
                  >
                    <LessonTypeIcon type={item.type} />
                    {item.label}
                  </Link>
                ))}
                <div className="ml-auto flex items-center gap-1.5 text-xs text-muted-foreground">
                  <PlayCircle className="w-3.5 h-3.5 text-primary" />
                  Available lessons
                </div>
              </div>
              <div className="border rounded-md overflow-hidden divide-y">
                <CourseLessonRows courseId={course.id} slug={course.slug} lessons={visibleLessons.map(({id,title,lesson_type,is_free_preview,position})=>({id,title,lesson_type,is_free_preview,position}))}/>
                {visibleLessons.length === 0 && (
                  <div className="px-4 py-6 text-sm text-muted-foreground">
                    No {selectedType === "all" ? "" : selectedType} lessons are available for this course yet.
                  </div>
                )}
              </div>


            </div>
          </div>

          <div className="lg:col-span-1">
            <div className="border rounded-md overflow-hidden lg:sticky lg:top-20">
              {course.thumbnail_url ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={course.thumbnail_url}
                  alt={course.title}
                  className="w-full aspect-video object-cover"
                />
              ) : (
                <div className="border-b bg-muted px-5 py-3 flex items-center gap-2 text-muted-foreground">
                  <BookOpen aria-hidden size={20}/><span className="font-semibold">Course enrollment</span>
                </div>
              )}
              <div className="p-5">
                <div className="text-2xl font-bold mb-4">
                  {formatPrice(course.price)}
                </div>

                <EnrollButton
                  courseId={course.id}
                  courseSlug={course.slug}
                  firstLessonId={publishedLessons[0]?.id || ""}
                  lessonIds={publishedLessons.map(lesson => lesson.id)}
                  price={course.price}
                />

                <ul className="mt-4 space-y-2">
                  <li className="flex items-center gap-2 text-sm text-muted-foreground">
                    <PlayCircle className="w-4 h-4 text-primary" />
                    {publishedLessons.length} {publishedLessons.length === 1 ? "lesson" : "lessons"}
                  </li>
                  {freePreviewLessons.length > 0 && (
                    <li className="flex items-center gap-2 text-sm text-muted-foreground">
                      <Check aria-hidden size={16} className="text-primary"/>
                      {freePreviewLessons.length} free preview {freePreviewLessons.length === 1 ? "lesson" : "lessons"}
                    </li>
                  )}
                  <li className="flex items-center gap-2 text-sm text-muted-foreground capitalize">
                    <GraduationCap size={17} aria-hidden/>
                    {course.level} level
                  </li>
                  {course.certificate_available && <li className="flex items-center gap-2 text-sm text-muted-foreground">
                    <Award size={17} aria-hidden/>
                    Complete every lesson and pass the approved quiz to qualify for a course certificate.
                  </li>}
                </ul>
              </div>
            </div>
          </div>

        </div>
      </main>
    </>
  );
}
