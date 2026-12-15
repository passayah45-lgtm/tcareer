"""Original English pilot manuscripts. Proposed levels; no publication on import."""
from dataclasses import dataclass


@dataclass
class Module:
    level:str
    title:str
    objective:str
    skill:str
    kind:str
    content:dict
    instructions:str
    extra:dict


def choice(prompt,options,correct,why):
    return dict(kind="choice",prompt=prompt,choices=options,expected=[correct],explanation=why)


def blank(prompt,accepted,explanation,hint):
    return dict(kind="blank",prompt=prompt,expected=accepted,explanation=explanation,hint=hint)


def dialogue(level,title,obj,scene,phrases,criteria):
    return Module(level,title,obj,"speaking","speaking",
        dict(topic=scene,expressions=phrases,duration_minutes=2,criteria=criteria),
        "Prepare three key words. Rehearse aloud, then write what you communicated.",
        dict(preparation="Choose a fictional identity or situation. Do not share contact details.",
             guidance="Role-play the listener. Ask one natural follow-up question; note one successful communication choice."))


def writing(level,title,obj,task,model,criteria):
    return Module(level,title,obj,"writing","quiz",dict(questions=[dict(kind="short",prompt=task,
        explanation=criteria)]),"Plan, write and revise your response. This task has no automatic score.",
        dict(examples=model,preparation=criteria,guidance="Respond to meaning first, then suggest one specific revision."))


def reading(level,title,obj,passage,gloss,questions):
    return Module(level,title,obj,"reading","reading",dict(passage_title=title,passage=passage,
        vocabulary=gloss,questions=questions),"Read the whole notice for its purpose. Read again to check the details.",{})


def grammar(level,title,obj,rule,example,mistake,correction,questions):
    return Module(level,title,obj,"grammar","grammar",dict(questions=questions),
        "Compare the examples in the resource library, then enter just the missing word.",
        dict(rules=rule,examples=example,mistakes=mistake,corrected=correction))


MODULES=[
dialogue("A1","Introducing yourself","Introduce yourself and ask a partner one question.",
    "At your first English club meeting, greet a partner, give a name you choose and ask their name. Respond to their introduction.",
    "Hello, I'm ... / What's your name? / Nice to meet you.","Did the listener learn your name? Did you invite them to reply?"),
writing("A1","People in my life","Introduce two people using short linked sentences.",
    "Write a welcome message introducing two real or imaginary people. Say how you know them and name one interest each.",
    "This is my neighbour Ada. She likes music. Jo is my cousin. We draw together.",
    "Check that a reader can match each person to a relationship and an interest."),
grammar("A1","A morning routine","Describe a regular routine using the present simple.",
    "With he, she or it, the affirmative verb usually ends in -s. After does, use the base form.",
    "I cook at home. Sam cooks at home. Does Sam cook on Fridays?","Does Mia works here?","Does Mia work here?",
    [blank("Every morning, Lina ___ at eight. (start)",["starts"],"Lina is one person, so start takes -s.","Look at the subject."),
     blank("Does Lina ___ home at six? (leave)",["leave"],"Does carries the third-person ending; leave stays in its base form.","Look at the helping verb.")]),
reading("A1","The club timetable","Find a day and time in a short timetable.",
    "English club: Tuesday at ten in Room 2. On Friday the club meets at eleven in the garden. Bring a pencil on both days.",
    "Both days means Tuesday and Friday.",
    [choice("Why was this notice written?",["To tell people when and where to meet","To sell pencils","To cancel Friday"],"To tell people when and where to meet","It gives a day, time and place for each meeting."),
     choice("Where should you go at eleven on Friday?",["Room 2","The garden","The office"],"The garden","The second sentence gives Friday's meeting place.")]),
dialogue("A1","Finding the bus stop","Ask politely for directions and check the answer.",
    "You are by a library. Ask a passer-by how to get to the bus stop. They say to turn left at the bank. Repeat the instruction to check it.",
    "Excuse me / Could you tell me the way to ...? / Left at the bank, right?",
    "The listener understands the destination, the turn and your check question."),
dialogue("A1","At the market","Ask a price and confirm a quantity.",
    "At a pretend market choose two items. Ask the price of one, request a quantity, then check what you will receive.",
    "How much is ...? / Two, please. / Is that for both?","Name the item and quantity clearly. Check before ending the exchange."),
grammar("A2","A day that changed","Describe a completed event and form a past question.",
    "Use the past form for a finished affirmative action. After did, use the base form.",
    "They waited outside yesterday. Did they wait long?","Did you waited outside?","Did you wait outside?",
    [blank("Last Friday we ___ the new centre. (visit)",["visited"],"Last Friday is finished time; visit is a regular verb.","Look at the time expression."),
     blank("Did you ___ a guide there? (meet)",["meet"],"Did marks past time, so meet stays unchanged.","Which word already marks past time?")]),
writing("A2","Making an arrangement","Confirm a plan with a time, place and alternative.",
    "Write your partner a short message confirming tomorrow's meeting. Say where to meet and give an alternative if it rains.",
    "Let's meet outside the station at nine. If it rains, I'll wait inside by the map. Does that work for you?",
    "Check that your partner knows the time, the first meeting point and what to do if the weather changes."),
reading("A2","A different platform","Use a travel update to choose a route.",
    "The 10:20 train to Green Hill leaves from platform 4 today, not platform 1. The lift to platform 4 is closed. For a step-free route, take the ramp beside the ticket desk. The departure time has not changed.",
    "Step-free means there are no stairs on that route.",
    [choice("What changed for all passengers?",["The platform","The train's departure time","The destination"],"The platform","The notice changes platform 1 to platform 4 but keeps the time."),
     choice("Which route avoids stairs?",["The closed lift","The ramp by the ticket desk","Platform 1"],"The ramp by the ticket desk","The notice explicitly directs step-free travellers to the ramp.")]),
writing("A2","Work and study","Write an everyday email asking for practical information.",
    "Ask a course organiser about evening classes. Say why evenings suit you and ask two practical questions.",
    "Hello, I work in the morning and would like to join an evening class. What time does it start? Do I need a notebook? Thank you, Ren",
    "Include a greeting, your reason, two clear questions and a closing. Read it as the organiser: can you answer both questions?"),
dialogue("A2","Changing an appointment","Ask to change an appointment and confirm the new details.",
    "A fictional appointment clashes with your bus journey. Call the desk, explain the scheduling problem, request another time, and repeat the new details. No health information is needed.",
    "I have an appointment at ... / Is ... available instead? / So that's ...",
    "State the old time, request a change politely and confirm the replacement."),
grammar("A2","Choosing between two places","Compare practical options using common comparative forms.",
    "Many short adjectives take -er. Use than to introduce the second option. The comparative of good is better.",
    "The park is quieter than the square. The second bus is better for me.","This room is more cheaper.","This room is cheaper.",
    [blank("This route is shorter ___ the old route.",["than"],"Than introduces the second thing being compared.","Which word introduces a comparison?"),
     blank("For a small group, this room is ___ than that noisy hall. (good)",["better"],"Good has the irregular comparative better.","This adjective has an irregular form.")]),
writing("B1","An experience and a goal","Connect a past experience to a realistic future goal.",
    "Write a paragraph about a project, real or invented. Explain what happened, what you learned and one step you plan to take next.",
    "When our club organised a reading evening, I forgot to check the chairs. We borrowed some in time. Next month I will use a checklist before inviting anyone.",
    "A reader should understand the event, the lesson you drew and why the next step follows."),
reading("B1","A handover note","Recognise completed tasks and identify what a colleague still needs to do.",
    "To the evening team: I put the display boards in the hall. The labels are ready but are still on my desk. Please attach them before the visitors arrive at six. We can leave the posters until tomorrow because that room is closed today. Thanks, Lea.",
    "A handover note tells the next team about work already done and work still needed.",
    [choice("What is the main purpose?",["To give the evening team a priority","To advertise a poster sale","To close the hall"],"To give the evening team a priority","Lea distinguishes completed work from the labels that need attention."),
     choice("Why can the posters wait?",["The labels are missing","The room with the posters is closed","Visitors arrive tomorrow"],"The room with the posters is closed","Lea explicitly connects the delay to the closed room.")]),
dialogue("B1","Supporting an opinion","Give a reason, an example and a respectful response to a different view.",
    "Your club can spend one evening on a conversation game or a reading circle. Recommend one. Your partner recommends the other. Acknowledge one benefit of their idea before responding.",
    "I would choose ... because ... / For example ... / I see your point about ...",
    "Is the reason connected to the choice? Is the example specific? Does the reply address the other view?"),
dialogue("B1","Solving a shared problem","Compare solutions and agree on an actionable plan.",
    "Two groups need the same quiet room. One group needs twenty minutes for interviews; the other needs forty minutes to plan. Offer two possible arrangements and agree who will do what and when.",
    "One option would be ... / The drawback is ... / Shall we agree to ...?",
    "Identify the constraint, compare two workable options, then confirm a concrete agreement."),
]

def word_set(level,title,obj,entries):
    return Module(level,title,obj,"vocabulary","flashcards",dict(cards=[dict(word=w,definition=d,example=e,
        part_of_speech=p,usage=u) for w,d,e,p,u in entries]),"Read each expression, recall its meaning, then reveal the card.",{})


SUPPLEMENTS=[
word_set("A1","Words for finding a place","Use location expressions in a short exchange.",[
    ("opposite","On the other side, facing something.","The stop is opposite the library.","preposition","Name a landmark after opposite."),
    ("on the corner","At the place where two streets meet.","The bank is on the corner.","phrase","Use it to locate a building."),
    ("turn left","Change direction to your left.","Turn left at the shop.","verb phrase","Add at and a landmark to make the direction precise.")]),
word_set("A2","Words for changing plans","Suggest and confirm a new time.",[
    ("available","Free to meet or use.","Are you available after lunch?","adjective","Use available at with a time, or on with a day."),
    ("instead","As a replacement for another choice.","Could we meet on Thursday instead?","adverb","At the end of a suggestion it signals a change."),
    ("confirm","Say that a detail is settled or correct.","Please confirm the new time.","verb","Say what detail needs checking.")]),
]

# These manuscripts must not be published without a suitable consented recording and specialist review.
AUDIO_DRAFTS=[
("A1","A pickup time","listening","Find a time and meeting point.",
 "Meet me at the bookshop at two. Not the shop by the river: the one next to the station. I will wait by the door.",
 [choice("Which bookshop is the meeting point?",["The one by the river","The one next to the station"],"The one next to the station","The speaker corrects the first possible location."),
  choice("When should you meet?",["At two","At twelve"],"At two","The first sentence gives the meeting time.")]),
("A2","Changing our lunch plan","listening","Identify the reason for a change and the alternative.",
 "The garden cafe has no tables today. Let's take our sandwiches to the square instead. Meet at the small clock at half past twelve, not outside the cafe.",
 [choice("Why has the plan changed?",["The cafe has no tables","The square is closed"],"The cafe has no tables","The opening sentence gives the reason."),
  choice("Where will the friends meet?",["Outside the cafe","At the small clock"],"At the small clock","The speaker specifies the new meeting point in the final sentence.")]),
]
PRONUNCIATION_DRAFTS=[
 ("A1","Hearing two different words","Distinguish the vowels in ship and sheep in a short phrase.",
  "Listen first without reading. Point to a boat or an animal picture, then repeat the model phrase. Ask a partner which picture they heard.",
  "Record contrasting words and short phrases in a consistent accent; prepare image descriptions. Specialist to verify contrast and intelligibility."),
 ("A2","Making the change clear","Use stress and intonation to correct a misunderstood arrangement.",
  "Listen to 'Tuesday, not Thursday' and 'At TWO, not at TEN'. Identify the corrected detail. Repeat, then practise 'At two?' as a genuine check question.",
  "Record whole phrases with sentence stress and a natural check question. Add a word-stress model for appointment; specialist to check accent and pacing."),
]
