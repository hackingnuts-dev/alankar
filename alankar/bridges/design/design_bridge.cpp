/* The design and 3D pillar's bridge to OpenCASCADE (OCCT): solid shapes, made exactly (a cylinder is a true
   cylinder, not a mesh), joined, cut, rounded, moved, turned and repeated, measured, checked for printing, and
   saved as STL, 3MF or STEP (alankar/bridges/design/pillar.py has the sentences each function is for).

   Built once into alankar_design.dll, with the C library as a DLL (/MD) as OCCT is. Every function is plain C, in
   the shape of a bridge call (int f(values, &answer, &problem, alloc)), so the program, with its own C library,
   never shares memory with it: it holds a shape as a pointer it gives back, and text and records it is given
   are made with the program's own alloc.

   Every length is in millimetres. x is to the right, y away from you (the front is the side nearest you), z up.
   A shape is made standing on the ground (z from 0 up), centred on x = 0, y = 0, as it would sit on a printer's
   bed.
*/

#include <BRepAdaptor_Curve.hxx>
#include <BRepAdaptor_Surface.hxx>
#include <BRepAlgoAPI_BuilderAlgo.hxx>
#include <BRepAlgoAPI_Common.hxx>
#include <BRepAlgoAPI_Cut.hxx>
#include <BRepAlgoAPI_Fuse.hxx>
#include <BRepBndLib.hxx>
#include <BRepBuilderAPI_MakeEdge.hxx>
#include <BRepBuilderAPI_MakeFace.hxx>
#include <BRepBuilderAPI_MakeWire.hxx>
#include <BRepBuilderAPI_Transform.hxx>
#include <BRepCheck_Analyzer.hxx>
#include <BRepFilletAPI_MakeChamfer.hxx>
#include <BRepFilletAPI_MakeFillet.hxx>
#include <BRepGProp.hxx>
#include <BRepMesh_IncrementalMesh.hxx>
#include <BRepOffsetAPI_ThruSections.hxx>
#include <BRepPrimAPI_MakeBox.hxx>
#include <BRepPrimAPI_MakeCone.hxx>
#include <BRepPrimAPI_MakeCylinder.hxx>
#include <BRepPrimAPI_MakePrism.hxx>
#include <BRepPrimAPI_MakeSphere.hxx>
#include <BRepTools.hxx>
#include <BRep_Builder.hxx>
#include <BRepBuilderAPI_NurbsConvert.hxx>
#include <BRep_Tool.hxx>
#include <Bnd_Box.hxx>
#include <GProp_GProps.hxx>
#include <GeomAPI_Interpolate.hxx>
#include <Geom_BSplineCurve.hxx>
#include <IFSelect_ReturnStatus.hxx>
#include <IntCurvesFace_ShapeIntersector.hxx>
#include <Interface_Static.hxx>
#include <Message.hxx>
#include <Message_Messenger.hxx>
#include <Message_PrinterOStream.hxx>
#include <NCollection_Array1.hxx>
#include <NCollection_HArray1.hxx>
#include <NCollection_IndexedMap.hxx>
#include <NCollection_List.hxx>
#include <Poly_PolygonOnTriangulation.hxx>
#include <Poly_Triangulation.hxx>
#include <STEPControl_Reader.hxx>
#include <STEPControl_Writer.hxx>
#include <ShapeUpgrade_UnifySameDomain.hxx>
#include <Standard_Failure.hxx>
#include <Standard_Version.hxx>
#include <NCollection_IndexedDataMap.hxx>
#include <TopExp.hxx>
#include <TopExp_Explorer.hxx>
#include <TopTools_ShapeMapHasher.hxx>
#include <TopoDS.hxx>
#include <TopoDS_Compound.hxx>
#include <TopoDS_Edge.hxx>
#include <TopoDS_Face.hxx>
#include <TopoDS_Shape.hxx>
#include <TopoDS_Vertex.hxx>
#include <TopoDS_Wire.hxx>
#include <gp_Ax1.hxx>
#include <gp_Ax2.hxx>
#include <gp_Pln.hxx>
#include <gp_Pnt.hxx>
#include <gp_Trsf.hxx>
#include <gp_Vec.hxx>

#include <algorithm>
#include <array>
#include <cerrno>
#include <cmath>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <unordered_map>
#include <vector>

#ifdef _WIN32
#define EXPORT extern "C" __declspec(dllexport)
#else
#define EXPORT extern "C" __attribute__((visibility("default")))
#endif

typedef void *(*Alloc)(int64_t size);

static const double PI = 3.14159265358979323846;

/* How finely a shape is made into triangles, for a file to print or for the window: no point of a triangle is
   more than LINEAR from the true surface, and no two neighbours turn by more than ANGULAR. */
static const double LINEAR = 0.01;   /* mm */
static const double ANGULAR = 0.2;   /* radians (about 11 degrees) */

typedef NCollection_IndexedMap<TopoDS_Shape, TopTools_ShapeMapHasher> ShapeMap;

/* --- mistakes ------------------------------------------------------------------------------------------------- */

struct Mistake {
    std::string said;
};

[[noreturn]] static void stop(const char *form, ...) {
    char text[2048];
    va_list args;
    va_start(args, form);
    vsnprintf(text, sizeof text, form, args);
    va_end(args);
    throw Mistake{ text };
}

static char *copy_text(const char *text, Alloc alloc) {
    size_t n = strlen(text);
    char *made = (char *)alloc((int64_t)n + 1);
    memcpy(made, text, n + 1);
    return made;
}

static void quiet();

/* Each function's body is between BEGIN and END: a mistake, or one OCCT reports, is told to the program. */
#define BEGIN                                                                                                    \
    quiet();                                                                                                     \
    try {
#define END                                                                                                      \
    }                                                                                                            \
    catch (const Mistake &m) {                                                                                   \
        *problem = copy_text(m.said.c_str(), alloc);                                                             \
        return 1;                                                                                                \
    }                                                                                                            \
    catch (const Standard_Failure &f) {                                                                          \
        std::string said = std::string("OpenCASCADE couldn't do this: ") + f.what();                             \
        *problem = copy_text(said.c_str(), alloc);                                                               \
        return 1;                                                                                                \
    }                                                                                                            \
    catch (const std::exception &e) {                                                                            \
        std::string said = std::string("This couldn't be done: ") + e.what();                                    \
        *problem = copy_text(said.c_str(), alloc);                                                               \
        return 1;                                                                                                \
    }                                                                                                            \
    return 0;

/* OCCT writes what it is doing (a STEP file's statistics, ...) on the program's own output: not here. */
static void quiet() {
    static bool done = false;
    if (done) return;
    done = true;
    Message::DefaultMessenger()->RemovePrinters(STANDARD_TYPE(Message_PrinterOStream));
}

/* --- values given and given back -------------------------------------------------------------------------- */

static double as_double(int64_t bits) {
    double d;
    memcpy(&d, &bits, sizeof d);
    return d;
}

static int64_t as_bits(double d) {
    int64_t bits;
    memcpy(&bits, &d, sizeof bits);
    return bits;
}

/* A shape the program holds: never changed once made (each sentence that changes one makes a new one). */
struct Shape {
    TopoDS_Shape s;
};

static const TopoDS_Shape &shape_at(const int64_t *values, int i) {
    Shape *given = (Shape *)(intptr_t)values[i];
    if (!given) stop("There is no shape here.");
    return given->s;
}

static void give(int64_t *answer, const TopoDS_Shape &s) {
    if (s.IsNull()) stop("This made no shape at all.");
    *answer = (int64_t)(intptr_t)new Shape{ s };
}

/* "1 millimetre", "2.5 millimetres" */
static std::string mm(double d) {
    char text[64];
    snprintf(text, sizeof text, "%g millimetre%s", d, d == 1 ? "" : "s");
    return text;
}

static double length_at(const int64_t *values, int i, const char *what) {
    double d = as_double(values[i]);
    if (!std::isfinite(d)) stop("%s isn't a number.", what);
    return d;
}

static double size_at(const int64_t *values, int i, const char *what) {
    double d = length_at(values, i, what);
    if (!(d > 0)) stop("%s must be more than 0 millimetres, but it is %g.", what, d);
    if (d > 1e7) stop("%s is %s: more than 10 kilometres, which is too big to make.", what, mm(d).c_str());
    return d;
}

static void *made(size_t size, Alloc alloc) {
    void *m = alloc((int64_t)size);
    memset(m, 0, size);
    return m;
}

/* --- facts about a shape ------------------------------------------------------------------------------------ */

struct Box3 {
    double x0, y0, z0, x1, y1, z1;
};

static Box3 bounds(const TopoDS_Shape &s) {
    Bnd_Box box;
    BRepBndLib::AddOptimal(s, box, Standard_False, Standard_False);
    if (box.IsVoid()) stop("This shape is empty.");
    Box3 b;
    box.Get(b.x0, b.y0, b.z0, b.x1, b.y1, b.z1);
    return b;
}

static int count(const TopoDS_Shape &s, TopAbs_ShapeEnum what) {
    ShapeMap found;
    TopExp::MapShapes(s, what, found);
    return found.Extent();
}

/* Volume and area are integrated to a relative error of 1e-10, adaptively: OCCT's default, a fixed number of points
   on each face, is exact for planes, cylinders, spheres and cones, but not for a spline face such as an aerofoil's
   (it made a wing's volume 21% too small). */
static const double INTEGRATED = 1e-10;

/* OCCT integrates a surface of linear extrusion (the side of an extruded aerofoil) wrongly: an extruded NACA 2412
   came out at twice its volume, though its triangles held the right one. The same shape with its surfaces as
   B-splines integrates right, so a shape with one is measured that way. */
static TopoDS_Shape to_measure(const TopoDS_Shape &s) {
    for (TopExp_Explorer f(s, TopAbs_FACE); f.More(); f.Next()) {
        GeomAbs_SurfaceType type = BRepAdaptor_Surface(TopoDS::Face(f.Current())).GetType();
        if (type == GeomAbs_SurfaceOfExtrusion || type == GeomAbs_SurfaceOfRevolution || type == GeomAbs_OffsetSurface)
            return BRepBuilderAPI_NurbsConvert(s, Standard_True).Shape();
    }
    return s;
}

static double volume(const TopoDS_Shape &s) {
    GProp_GProps props;
    BRepGProp::VolumeProperties(to_measure(s), props, INTEGRATED);
    return props.Mass();
}

static double area(const TopoDS_Shape &s) {
    GProp_GProps props;
    BRepGProp::SurfaceProperties(to_measure(s), props, INTEGRATED);
    return props.Mass();
}

static bool is_solid(const TopoDS_Shape &s) { return count(s, TopAbs_SOLID) > 0; }

static bool is_flat(const TopoDS_Shape &s) {
    if (is_solid(s) || count(s, TopAbs_FACE) != 1) return false;
    TopExp_Explorer face(s, TopAbs_FACE);
    return BRepAdaptor_Surface(TopoDS::Face(face.Current())).GetType() == GeomAbs_Plane;
}

/* --- making shapes ------------------------------------------------------------------------------------------ */

/* values: width (x), depth (y), height (z) */
EXPORT int alk_dsg_box(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    double w = size_at(values, 0, "A box's width"), d = size_at(values, 1, "A box's depth"),
           h = size_at(values, 2, "A box's height");
    give(answer, BRepPrimAPI_MakeBox(gp_Pnt(-w / 2, -d / 2, 0), w, d, h).Shape());
    END
}

/* values: radius, height */
EXPORT int alk_dsg_cylinder(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    double r = size_at(values, 0, "A cylinder's radius"), h = size_at(values, 1, "A cylinder's height");
    give(answer, BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), r, h).Shape());
    END
}

/* values: radius */
EXPORT int alk_dsg_sphere(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    double r = size_at(values, 0, "A sphere's radius");
    give(answer, BRepPrimAPI_MakeSphere(gp_Pnt(0, 0, r), r).Shape());
    END
}

/* values: radius at the bottom, radius at the top (0: a point), height */
EXPORT int alk_dsg_cone(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    double r1 = size_at(values, 0, "A cone's radius"), r2 = length_at(values, 1, "A cone's top radius"),
           h = size_at(values, 2, "A cone's height");
    if (r2 < 0) stop("A cone's top radius can't be less than 0, but it is %g.", r2);
    if (r2 == r1) stop("A cone whose top is as wide as its bottom is a cylinder: make a cylinder instead.");
    give(answer, BRepPrimAPI_MakeCone(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), r1, r2, h).Shape());
    END
}

/* --- joining and cutting ------------------------------------------------------------------------------------- */

/* Faces that lie on one plane or one cylinder are made one again after joining or cutting, so a box joined to a
   box beside it has one top, not two (and rounding its edges finds only the real ones). */
static TopoDS_Shape tidy(const TopoDS_Shape &s) {
    ShapeUpgrade_UnifySameDomain unify(s, Standard_True, Standard_True, Standard_False);
    unify.Build();
    return unify.Shape();
}

enum Combine { JOIN = 0, CUT = 1, OVERLAP = 2 };

static TopoDS_Shape combined(const TopoDS_Shape &a, const TopoDS_Shape &b, int how) {
    NCollection_List<TopoDS_Shape> first, second;
    first.Append(a);
    second.Append(b);
    BRepAlgoAPI_BooleanOperation *op;
    BRepAlgoAPI_Fuse fuse;
    BRepAlgoAPI_Cut cut;
    BRepAlgoAPI_Common common;
    op = how == JOIN ? (BRepAlgoAPI_BooleanOperation *)&fuse : how == CUT ? (BRepAlgoAPI_BooleanOperation *)&cut
                                                                         : (BRepAlgoAPI_BooleanOperation *)&common;
    op->SetArguments(first);
    op->SetTools(second);
    op->SetRunParallel(Standard_True);
    op->Build();
    if (!op->IsDone() || op->HasErrors())
        stop("I couldn't %s these shapes: OpenCASCADE found the surfaces too tangled to work out.",
             how == JOIN ? "join" : how == CUT ? "cut" : "find the overlap of");
    TopoDS_Shape result = tidy(op->Shape());
    if (count(result, TopAbs_FACE) == 0) {
        if (how == CUT) stop("Cutting this away leaves nothing of the shape.");
        if (how == OVERLAP) stop("These shapes don't overlap at all, so their overlap is nothing.");
    }
    return result;
}

/* values: a, b, and how: 0 join (a plus b), 1 cut (a minus b), 2 overlap (the part in both) */
EXPORT int alk_dsg_combine(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    const TopoDS_Shape &a = shape_at(values, 0), &b = shape_at(values, 1);
    int how = (int)values[2];
    if (how == CUT) {
        double before = is_solid(a) ? volume(a) : 0;
        TopoDS_Shape result = combined(a, b, CUT);
        if (is_solid(a) && fabs(volume(result) - before) <= 1e-9 * (1 + before))
            stop("What is cut away doesn't touch the shape, so nothing would be cut.");
        give(answer, result);
    } else {
        give(answer, combined(a, b, how));
    }
    END
}

/* --- holes ----------------------------------------------------------------------------------------------------- */

enum Side { TOP, BOTTOM, FRONT, BACK, LEFT, RIGHT };
static const char *SIDE_NAMES[] = { "top", "bottom", "front", "back", "left", "right" };

/* values: the shape, radius, depth (0: all the way through), side (Side), whether a place was given, and its two
   coordinates on that side: x and y for the top and bottom, x and z for the front and back, y and z for the left
   and right (without one: the middle of that side). */
EXPORT int alk_dsg_hole(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    const TopoDS_Shape &s = shape_at(values, 0);
    double r = size_at(values, 1, "A hole's radius"), depth = length_at(values, 2, "A hole's depth");
    int side = (int)values[3];
    if (side < 0 || side > RIGHT) stop("A hole is cut into the top, bottom, front, back, left or right.");
    if (depth < 0) stop("A hole's depth must be more than 0 millimetres, but it is %s.", mm(depth).c_str());
    if (!is_solid(s)) stop("A hole can only be cut into a solid shape.");
    Box3 b = bounds(s);
    double margin = 1 + 0.01 * std::max({ b.x1 - b.x0, b.y1 - b.y0, b.z1 - b.z0 });
    /* where the hole goes in (on the side of the shape's box), and which way */
    gp_Pnt start;
    gp_Dir into;
    double across;
    double u = values[4] ? as_double(values[5]) : 0, v = values[4] ? as_double(values[6]) : 0;
    switch (side) {
    case TOP:    start = gp_Pnt(values[4] ? u : (b.x0 + b.x1) / 2, values[4] ? v : (b.y0 + b.y1) / 2, b.z1);
                 into = gp_Dir(0, 0, -1); across = b.z1 - b.z0; break;
    case BOTTOM: start = gp_Pnt(values[4] ? u : (b.x0 + b.x1) / 2, values[4] ? v : (b.y0 + b.y1) / 2, b.z0);
                 into = gp_Dir(0, 0, 1); across = b.z1 - b.z0; break;
    case FRONT:  start = gp_Pnt(values[4] ? u : (b.x0 + b.x1) / 2, b.y0, values[4] ? v : (b.z0 + b.z1) / 2);
                 into = gp_Dir(0, 1, 0); across = b.y1 - b.y0; break;
    case BACK:   start = gp_Pnt(values[4] ? u : (b.x0 + b.x1) / 2, b.y1, values[4] ? v : (b.z0 + b.z1) / 2);
                 into = gp_Dir(0, -1, 0); across = b.y1 - b.y0; break;
    case LEFT:   start = gp_Pnt(b.x0, values[4] ? u : (b.y0 + b.y1) / 2, values[4] ? v : (b.z0 + b.z1) / 2);
                 into = gp_Dir(1, 0, 0); across = b.x1 - b.x0; break;
    default:     start = gp_Pnt(b.x1, values[4] ? u : (b.y0 + b.y1) / 2, values[4] ? v : (b.z0 + b.z1) / 2);
                 into = gp_Dir(-1, 0, 0); across = b.x1 - b.x0; break;
    }
    gp_Vec step(into);
    gp_Pnt outside = start.Translated(-margin * step);
    /* where the line of the hole first meets the shape */
    IntCurvesFace_ShapeIntersector hits;
    hits.Load(s, 1e-7);
    hits.Perform(gp_Lin(outside, into), 0, across + 2 * margin);
    if (!hits.IsDone() || hits.NbPnt() == 0)
        stop("A hole into the %s at that place would miss the shape: nothing of it is there.", SIDE_NAMES[side]);
    double first = 1e300;
    for (int i = 1; i <= hits.NbPnt(); i++) first = std::min(first, hits.WParameter(i));
    /* all the way through: from outside to outside; to a depth: from just outside where it goes in */
    gp_Pnt from = depth > 0 ? outside.Translated((first - margin) * step) : outside;
    double length = depth > 0 ? margin + depth : across + 2 * margin;
    TopoDS_Shape drill = BRepPrimAPI_MakeCylinder(gp_Ax2(from, into), r, length).Shape();
    double before = volume(s);
    TopoDS_Shape result = combined(s, drill, CUT);
    if (fabs(volume(result) - before) <= 1e-9 * (1 + before))
        stop("A hole into the %s at that place would miss the shape: nothing of it is there.", SIDE_NAMES[side]);
    give(answer, result);
    END
}

/* --- rounding and bevelling edges ----------------------------------------------------------------------------- */

enum Edges { ALL_EDGES, TOP_EDGES, BOTTOM_EDGES, VERTICAL_EDGES };

/* Is this edge a corner: two different faces meeting at an angle? Not a seam (where a cylinder's face meets itself,
   as the line down a hole's wall) or where faces meet smoothly (as a rounded edge's sides): neither can be rounded. */
static bool is_corner(const TopoDS_Edge &e, const NCollection_IndexedDataMap<TopoDS_Shape, NCollection_List<TopoDS_Shape>,
                                                                       TopTools_ShapeMapHasher> &faces_of) {
    const NCollection_List<TopoDS_Shape> &faces = faces_of.FindFromKey(e);
    if (faces.Extent() != 2) return false;
    TopoDS_Face f1 = TopoDS::Face(faces.First()), f2 = TopoDS::Face(faces.Last());
    if (f1.IsSame(f2)) return false;
    return BRep_Tool::Continuity(e, f1, f2) < GeomAbs_G1;
}

static std::vector<TopoDS_Edge> chosen_edges(const TopoDS_Shape &s, int which) {
    Box3 b = bounds(s);
    double tolerance = 1e-6 * (1 + std::max({ b.x1 - b.x0, b.y1 - b.y0, b.z1 - b.z0 }));
    NCollection_IndexedDataMap<TopoDS_Shape, NCollection_List<TopoDS_Shape>, TopTools_ShapeMapHasher> faces_of;
    TopExp::MapShapesAndAncestors(s, TopAbs_EDGE, TopAbs_FACE, faces_of);
    std::vector<TopoDS_Edge> found;
    for (int i = 1; i <= faces_of.Extent(); i++) {
        TopoDS_Edge e = TopoDS::Edge(faces_of.FindKey(i));
        if (BRep_Tool::Degenerated(e) || !is_corner(e, faces_of)) continue;
        Box3 eb = bounds(e);
        bool take = which == ALL_EDGES;
        if (which == TOP_EDGES) take = eb.z0 >= b.z1 - tolerance;
        if (which == BOTTOM_EDGES) take = eb.z1 <= b.z0 + tolerance;
        if (which == VERTICAL_EDGES) {
            BRepAdaptor_Curve c(e);
            take = c.GetType() == GeomAbs_Line && fabs(fabs(c.Line().Direction().Z()) - 1) < 1e-9;
        }
        if (take) found.push_back(e);
    }
    return found;
}

/* values: the shape, the radius (or for bevelling, the size), which edges (Edges), and whether to bevel them
   (cut them off flat) instead of rounding them */
EXPORT int alk_dsg_round(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    const TopoDS_Shape &s = shape_at(values, 0);
    bool bevel = values[3] != 0;
    double r = size_at(values, 1, bevel ? "A bevel's size" : "A rounding's radius");
    if (!is_solid(s)) stop("Only a solid shape's edges can be %s.", bevel ? "bevelled" : "rounded");
    std::vector<TopoDS_Edge> edges = chosen_edges(s, (int)values[2]);
    static const char *which[] = { "edges", "top edges", "bottom edges", "vertical edges" };
    if (edges.empty()) stop("This shape has no %s to %s.", which[values[2] & 3], bevel ? "bevel" : "round");
    TopoDS_Shape result;
    if (bevel) {
        BRepFilletAPI_MakeChamfer chamfer(s);
        for (const TopoDS_Edge &e : edges) chamfer.Add(r, e);
        chamfer.Build();
        if (!chamfer.IsDone())
            stop("I couldn't bevel the %s by %s: there isn't room (try a smaller size).", which[values[2] & 3],
                 mm(r).c_str());
        result = chamfer.Shape();
    } else {
        BRepFilletAPI_MakeFillet fillet(s);
        for (const TopoDS_Edge &e : edges) fillet.Add(r, e);
        fillet.Build();
        if (!fillet.IsDone())
            stop("I couldn't round the %s by %s: there isn't room for that radius (try a smaller one).",
                 which[values[2] & 3], mm(r).c_str());
        result = fillet.Shape();
    }
    if (!BRepCheck_Analyzer(result).IsValid())
        stop("Rounding the %s by %s made a broken shape: try a smaller radius.", which[values[2] & 3],
             mm(r).c_str());
    give(answer, result);
    END
}

/* --- moving, turning, sizing and repeating -------------------------------------------------------------------- */

static TopoDS_Shape moved(const TopoDS_Shape &s, const gp_Trsf &t) {
    return BRepBuilderAPI_Transform(s, t, Standard_True).Shape();
}

static gp_Dir axis_direction(int64_t axis) {
    if (axis < 0 || axis > 2) stop("An axis is x, y or z.");
    return axis == 0 ? gp_Dir(1, 0, 0) : axis == 1 ? gp_Dir(0, 1, 0) : gp_Dir(0, 0, 1);
}

/* values: the shape, and how far along x, y and z */
EXPORT int alk_dsg_move(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    gp_Trsf t;
    t.SetTranslation(gp_Vec(length_at(values, 1, "How far along x"), length_at(values, 2, "How far along y"),
                            length_at(values, 3, "How far along z")));
    give(answer, moved(shape_at(values, 0), t));
    END
}

/* values: the shape, the angle (degrees, anticlockwise looking from the axis's positive end), the axis (0 x, 1 y,
   2 z): turned around the line along that axis through 0, 0, 0 */
EXPORT int alk_dsg_rotate(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    gp_Trsf t;
    t.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), axis_direction(values[2])),
                  length_at(values, 1, "The angle") * PI / 180);
    give(answer, moved(shape_at(values, 0), t));
    END
}

/* values: the shape, how many times bigger (from 0, 0, 0) */
EXPORT int alk_dsg_scale(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    double k = as_double(values[1]);
    if (!(k > 0) || !std::isfinite(k)) stop("A shape can only be made a number of times bigger more than 0.");
    gp_Trsf t;
    t.SetScale(gp_Pnt(0, 0, 0), k);
    give(answer, moved(shape_at(values, 0), t));
    END
}

/* All the copies as one shape: joined where they touch, side by side where they don't. */
static TopoDS_Shape all_of(const std::vector<TopoDS_Shape> &copies) {
    NCollection_List<TopoDS_Shape> first, rest;
    first.Append(copies[0]);
    for (size_t i = 1; i < copies.size(); i++) rest.Append(copies[i]);
    if (rest.IsEmpty()) return copies[0];
    BRepAlgoAPI_Fuse fuse;
    fuse.SetArguments(first);
    fuse.SetTools(rest);
    fuse.SetRunParallel(Standard_True);
    fuse.Build();
    if (!fuse.IsDone() || fuse.HasErrors()) stop("I couldn't join the copies: their surfaces are too tangled.");
    return tidy(fuse.Shape());
}

static int64_t copies_wanted(int64_t n) {
    if (n < 1) stop("A shape is repeated at least once, but this asks for %lld times.", (long long)n);
    if (n > 10000) stop("A shape can be repeated at most 10000 times, but this asks for %lld.", (long long)n);
    return n;
}

/* values: the shape, how many, the gap from one to the next, the axis (0 x, 1 y, 2 z) */
EXPORT int alk_dsg_repeat(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    const TopoDS_Shape &s = shape_at(values, 0);
    int64_t n = copies_wanted(values[1]);
    double gap = length_at(values, 2, "How far apart");
    gp_Vec along(axis_direction(values[3]));
    std::vector<TopoDS_Shape> copies;
    for (int64_t i = 0; i < n; i++) {
        gp_Trsf t;
        t.SetTranslation(along * (gap * (double)i));
        copies.push_back(moved(s, t));
    }
    give(answer, all_of(copies));
    END
}

/* values: the shape, how many, the axis: evenly spaced all the way round the line along it through 0, 0, 0 */
EXPORT int alk_dsg_repeat_around(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    const TopoDS_Shape &s = shape_at(values, 0);
    int64_t n = copies_wanted(values[1]);
    gp_Ax1 axis(gp_Pnt(0, 0, 0), axis_direction(values[2]));
    std::vector<TopoDS_Shape> copies;
    for (int64_t i = 0; i < n; i++) {
        gp_Trsf t;
        t.SetRotation(axis, 2 * PI * (double)i / (double)n);
        copies.push_back(moved(s, t));
    }
    give(answer, all_of(copies));
    END
}

/* --- aerofoils and flat shapes ------------------------------------------------------------------------------- */

/* A NACA four-digit aerofoil (NACA Report 460, 1933; Abbott and von Doenhoff, "Theory of Wing Sections", 1959):
   MPTT is a camber of M% of the chord, at P tenths of the chord back, and a thickness of TT% of the chord. Points
   along the chord are closer together at its ends (cosine spacing), where the shape bends most. */
struct Aerofoil {
    std::vector<double> x, z;   /* upper surface from the trailing edge to the nose, then lower back again */
};

static void naca_point(double m, double p, double t, double c, double xc, double *xu, double *zu, double *xl,
                       double *zl) {
    double yt = 5 * t * (0.2969 * sqrt(xc) - 0.1260 * xc - 0.3516 * xc * xc + 0.2843 * xc * xc * xc
                         - 0.1015 * xc * xc * xc * xc);
    double yc = 0, slope = 0;
    if (m > 0) {
        if (xc < p) {
            yc = m / (p * p) * (2 * p * xc - xc * xc);
            slope = 2 * m / (p * p) * (p - xc);
        } else {
            yc = m / ((1 - p) * (1 - p)) * ((1 - 2 * p) + 2 * p * xc - xc * xc);
            slope = 2 * m / ((1 - p) * (1 - p)) * (p - xc);
        }
    }
    double theta = atan(slope);
    *xu = c * (xc - yt * sin(theta));
    *zu = c * (yc + yt * cos(theta));
    *xl = c * (xc + yt * sin(theta));
    *zl = c * (yc - yt * cos(theta));
}

static Aerofoil naca(int64_t code, double chord) {
    if (code < 1 || code > 9999)
        stop("A NACA aerofoil here has four digits, such as 2412 or 0012, but this is %lld.", (long long)code);
    double m = (double)(code / 1000) / 100, p = (double)(code / 100 % 10) / 10, t = (double)(code % 100) / 100;
    if (t <= 0) stop("NACA %04lld has no thickness: its last two digits are its thickness.", (long long)code);
    if ((m > 0) != (p > 0))
        stop("NACA %04lld can't be made: its first digit (the camber) and second (where the camber is highest) "
             "must both be 0 or neither.", (long long)code);
    const int N = 120;
    Aerofoil a;
    std::vector<double> ux, uz, lx, lz;
    for (int i = 0; i <= N; i++) {
        double xc = 0.5 * (1 - cos(PI * i / N));
        double xu, zu, xl, zl;
        naca_point(m, p, t, chord, xc, &xu, &zu, &xl, &zl);
        ux.push_back(xu), uz.push_back(zu), lx.push_back(xl), lz.push_back(zl);
    }
    for (int i = N; i >= 0; i--) a.x.push_back(ux[i]), a.z.push_back(uz[i]);
    for (int i = 1; i <= N; i++) a.x.push_back(lx[i]), a.z.push_back(lz[i]);
    return a;
}

/* values: the four digits (as a whole number: 12 is 0012), the chord. The flat shape lies in the x-z plane, nose at
   0, 0, 0 and trailing edge along +x, facing +y (so 'extruded by' makes a wing along y). */
EXPORT int alk_dsg_aerofoil(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    double chord = size_at(values, 1, "An aerofoil's chord");
    Aerofoil a = naca(values[0], chord);
    int n = (int)a.x.size();
    occ::handle<NCollection_HArray1<gp_Pnt>> points = new NCollection_HArray1<gp_Pnt>(1, n);
    for (int i = 0; i < n; i++) points->SetValue(i + 1, gp_Pnt(a.x[i], 0, a.z[i]));
    GeomAPI_Interpolate curve(points, Standard_False, 1e-9);
    curve.Perform();
    if (!curve.IsDone()) stop("I couldn't draw this aerofoil's outline.");
    BRepBuilderAPI_MakeWire wire;
    wire.Add(BRepBuilderAPI_MakeEdge(curve.Curve()).Edge());
    gp_Pnt last(a.x[n - 1], 0, a.z[n - 1]), first(a.x[0], 0, a.z[0]);
    if (last.Distance(first) > 1e-9) wire.Add(BRepBuilderAPI_MakeEdge(last, first).Edge());  /* the trailing edge */
    if (!wire.IsDone()) stop("I couldn't close this aerofoil's outline.");
    TopoDS_Face face = BRepBuilderAPI_MakeFace(wire.Wire(), Standard_True).Face();
    BRepAdaptor_Surface plane(face);
    gp_Dir normal = plane.Plane().Axis().Direction();
    if (face.Orientation() == TopAbs_REVERSED) normal.Reverse();
    if (normal.Y() < 0) face.Reverse();  /* (facing +y) */
    give(answer, face);
    END
}

/* values: a flat shape, how far: pushed out along the way it faces into a solid */
EXPORT int alk_dsg_extrude(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    const TopoDS_Shape &s = shape_at(values, 0);
    double d = size_at(values, 1, "How far it is extruded");
    if (!is_flat(s)) stop("Only a flat shape (such as an aerofoil) can be extruded; this one is solid already.");
    TopExp_Explorer f(s, TopAbs_FACE);
    TopoDS_Face face = TopoDS::Face(f.Current());
    BRepAdaptor_Surface plane(face);
    gp_Dir normal = plane.Plane().Axis().Direction();
    if (face.Orientation() == TopAbs_REVERSED) normal.Reverse();
    give(answer, BRepPrimAPI_MakePrism(s, gp_Vec(normal) * d).Shape());
    END
}

/* values: two flat shapes: the solid that goes smoothly from the first to the second (a wing from its root to its
   tip) */
EXPORT int alk_dsg_loft(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    BRepOffsetAPI_ThruSections loft(Standard_True, Standard_False, 1e-6);
    for (int i = 0; i < 2; i++) {
        const TopoDS_Shape &s = shape_at(values, i);
        if (!is_flat(s)) stop("A loft goes from one flat shape (such as an aerofoil) to another.");
        TopExp_Explorer f(s, TopAbs_FACE);
        loft.AddWire(BRepTools::OuterWire(TopoDS::Face(f.Current())));
    }
    loft.CheckCompatibility(Standard_True);
    loft.Build();
    if (!loft.IsDone()) stop("I couldn't make a solid from the first shape to the second.");
    give(answer, loft.Shape());
    END
}

/* --- measuring --------------------------------------------------------------------------------------------------- */

/* A size less than this (a micrometre) is 0: a flat shape's box is as thick as OpenCASCADE's tolerance. */
static const double FLAT = 1e-6;

/* values: the shape, which: 0 volume (cubic mm), 1 surface area (square mm), 2 width, 3 depth, 4 height (mm) */
EXPORT int alk_dsg_measure(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    const TopoDS_Shape &s = shape_at(values, 0);
    double v = 0;
    switch (values[1]) {
    case 0: v = volume(s); break;
    case 1: v = area(s); break;
    default: {
        Box3 b = bounds(s);
        v = values[1] == 2 ? b.x1 - b.x0 : values[1] == 3 ? b.y1 - b.y0 : b.z1 - b.z0;
        if (fabs(v) < FLAT) v = 0;
    }
    }
    *answer = as_bits(v);
    END
}

/* A shape as text: what it is, and its size. */
EXPORT char *alk_dsg_text(void *value, Alloc alloc) {
    quiet();
    if (!value) return copy_text("nothing", alloc);
    try {
        const TopoDS_Shape &s = ((Shape *)value)->s;
        Box3 b = bounds(s);
        char text[256];
        int solids = count(s, TopAbs_SOLID);
        const char *what = solids == 1 ? "a solid" : solids > 1 ? "solids" : is_flat(s) ? "a flat shape" : "a shape";
        snprintf(text, sizeof text, "%s %.6g by %.6g by %.6g millimetres", what, fabs(b.x1 - b.x0) < FLAT ? 0 : b.x1 - b.x0,
                 fabs(b.y1 - b.y0) < FLAT ? 0 : b.y1 - b.y0, fabs(b.z1 - b.z0) < FLAT ? 0 : b.z1 - b.z0);
        return copy_text(text, alloc);
    } catch (...) {
        return copy_text("a shape", alloc);
    }
}

/* --- triangles: for a file to print, and for the window ------------------------------------------------------- */

struct Mesh {
    std::vector<double> xyz;    /* 3 for each point */
    std::vector<int> tris;      /* 3 for each triangle: points, anticlockwise seen from outside */
};

/* The shape as triangles that fit together exactly: where two faces meet, both use the same points along their
   edge (OCCT's mesh of each edge, shared by the faces on either side), so a closed solid gives a closed mesh. */
static Mesh mesh_of(const TopoDS_Shape &s) {
    BRepMesh_IncrementalMesh(s, LINEAR, Standard_False, ANGULAR, Standard_True);
    ShapeMap vertices, edges;
    TopExp::MapShapes(s, TopAbs_VERTEX, vertices);
    TopExp::MapShapes(s, TopAbs_EDGE, edges);
    Mesh m;
    std::vector<int> vertex_point(vertices.Extent() + 1, -1);
    std::vector<std::vector<int>> edge_points(edges.Extent() + 1);
    auto add_point = [&](const gp_Pnt &p) {
        m.xyz.push_back(p.X()), m.xyz.push_back(p.Y()), m.xyz.push_back(p.Z());
        return (int)(m.xyz.size() / 3 - 1);
    };
    auto point_of_vertex = [&](const TopoDS_Vertex &v) {
        int i = vertices.FindIndex(v);
        if (i == 0) return add_point(BRep_Tool::Pnt(v));
        if (vertex_point[i] < 0) vertex_point[i] = add_point(BRep_Tool::Pnt(v));
        return vertex_point[i];
    };
    for (TopExp_Explorer f(s, TopAbs_FACE); f.More(); f.Next()) {
        TopoDS_Face face = TopoDS::Face(f.Current());
        TopLoc_Location where;
        const occ::handle<Poly_Triangulation> &t = BRep_Tool::Triangulation(face, where);
        if (t.IsNull()) stop("I couldn't make one of this shape's faces into triangles.");
        gp_Trsf to_world = where.Transformation();
        std::vector<int> point(t->NbNodes() + 1, -1);
        for (TopExp_Explorer e(face, TopAbs_EDGE); e.More(); e.Next()) {
            TopoDS_Edge edge = TopoDS::Edge(e.Current());
            const occ::handle<Poly_PolygonOnTriangulation> &on = BRep_Tool::PolygonOnTriangulation(edge, t, where);
            if (on.IsNull()) continue;
            int n = on->NbNodes();
            TopoDS_Vertex first, last;
            TopExp::Vertices(TopoDS::Edge(edge.Oriented(TopAbs_FORWARD)), first, last);
            if (BRep_Tool::Degenerated(edge)) {  /* (a sphere's pole: one point) */
                int p = point_of_vertex(first);
                for (int k = 1; k <= n; k++) point[on->Node(k)] = p;
                continue;
            }
            std::vector<int> &shared = edge_points[edges.FindIndex(edge)];
            if (shared.empty()) {
                shared.resize(n);
                shared[0] = point_of_vertex(first);
                shared[n - 1] = point_of_vertex(last);
                for (int k = 2; k < n; k++) shared[k - 1] = add_point(t->Node(on->Node(k)).Transformed(to_world));
            } else if ((int)shared.size() != n) {
                stop("Two faces of this shape were made into triangles that don't meet along their edge.");
            }
            for (int k = 1; k <= n; k++) point[on->Node(k)] = shared[k - 1];
        }
        for (int i = 1; i <= t->NbNodes(); i++)
            if (point[i] < 0) point[i] = add_point(t->Node(i).Transformed(to_world));
        bool reversed = face.Orientation() == TopAbs_REVERSED;
        for (int i = 1; i <= t->NbTriangles(); i++) {
            int a, b, c;
            t->Triangle(i).Get(a, b, c);
            if (reversed) std::swap(b, c);
            a = point[a], b = point[b], c = point[c];
            if (a == b || b == c || a == c) continue;  /* (one squeezed to nothing where an edge was) */
            m.tris.push_back(a), m.tris.push_back(b), m.tris.push_back(c);
        }
    }
    return m;
}

/* --- checking triangles for printing ----------------------------------------------------------------------------- */

struct Check {
    bool watertight = false, ready = false;
    int64_t triangles = 0, open_edges = 0, shared_edges = 0, wrong_way = 0, slivers = 0, crossing = 0;
    double volume = 0, x0 = 0, y0 = 0, z0 = 0, x1 = 0, y1 = 0, z1 = 0;
    std::string problems;
};

struct V3 {
    double x, y, z;
};
static V3 sub(V3 a, V3 b) { return { a.x - b.x, a.y - b.y, a.z - b.z }; }
static V3 cross(V3 a, V3 b) { return { a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x }; }
static double dot(V3 a, V3 b) { return a.x * b.x + a.y * b.y + a.z * b.z; }

/* Do two triangles cross (each passes through the other's inside)? Möller's test: each triangle's corners must lie on
   both sides of the other's plane, and then the two lines where they meet that line must overlap. Triangles that only
   touch are not crossing. */
static bool cross_each_other(const V3 *a, const V3 *b, double eps) {
    V3 na = cross(sub(a[1], a[0]), sub(a[2], a[0])), nb = cross(sub(b[1], b[0]), sub(b[2], b[0]));
    double la = sqrt(dot(na, na)), lb = sqrt(dot(nb, nb));
    if (la == 0 || lb == 0) return false;
    double db[3], da[3];
    for (int i = 0; i < 3; i++) {
        db[i] = dot(na, sub(b[i], a[0])) / la;
        da[i] = dot(nb, sub(a[i], b[0])) / lb;
        if (fabs(db[i]) < eps) db[i] = 0;
        if (fabs(da[i]) < eps) da[i] = 0;
    }
    auto one_side = [](const double *d) {
        return (d[0] >= 0 && d[1] >= 0 && d[2] >= 0) || (d[0] <= 0 && d[1] <= 0 && d[2] <= 0);
    };
    if (one_side(db) || one_side(da)) return false;  /* (also: in one plane, which a good mesh only has side by side) */
    V3 line = cross(na, nb);
    /* the stretch of the line each triangle covers */
    auto stretch = [&](const V3 *t, const double *d, double *lo, double *hi) {
        double p[3];
        for (int i = 0; i < 3; i++) p[i] = dot(line, t[i]);
        /* the corner alone on its side of the other's plane (as in Möller's compute_intervals) */
        int alone;
        if (d[0] * d[1] > 0) alone = 2;
        else if (d[0] * d[2] > 0) alone = 1;
        else if (d[1] * d[2] > 0 || d[0] != 0) alone = 0;
        else if (d[1] != 0) alone = 1;
        else alone = 2;
        int o1 = (alone + 1) % 3, o2 = (alone + 2) % 3;
        auto meet = [&](int o) {  /* where the edge from the lone corner to o crosses the plane */
            return d[alone] == d[o] ? p[o] : p[alone] + (p[o] - p[alone]) * d[alone] / (d[alone] - d[o]);
        };
        double t1 = meet(o1), t2 = meet(o2);
        *lo = std::min(t1, t2), *hi = std::max(t1, t2);
    };
    double alo, ahi, blo, bhi;
    stretch(a, da, &alo, &ahi);
    stretch(b, db, &blo, &bhi);
    double slack = eps * sqrt(dot(line, line));
    return ahi > blo + slack && bhi > alo + slack;
}

static void add_problem(Check &c, const std::string &said) {
    if (!c.problems.empty()) c.problems += "; ";
    c.problems += said;
}

/* Is this mesh ready to print? Closed (every edge has exactly two triangles), every triangle the same way round,
   enclosing a volume (more than 0: not inside out), no triangle squeezed to nothing, and no triangle passing
   through another. */
static Check check_mesh(const std::vector<double> &xyz, const std::vector<int> &tris) {
    Check c;
    size_t nt = tris.size() / 3, np = xyz.size() / 3;
    c.triangles = (int64_t)nt;
    if (nt == 0) {
        c.problems = "it has no triangles";
        return c;
    }
    auto P = [&](int i) { return V3{ xyz[3 * i], xyz[3 * i + 1], xyz[3 * i + 2] }; };
    c.x0 = c.y0 = c.z0 = 1e300;
    c.x1 = c.y1 = c.z1 = -1e300;
    for (size_t i = 0; i < np; i++) {
        V3 p = P((int)i);
        c.x0 = std::min(c.x0, p.x), c.y0 = std::min(c.y0, p.y), c.z0 = std::min(c.z0, p.z);
        c.x1 = std::max(c.x1, p.x), c.y1 = std::max(c.y1, p.y), c.z1 = std::max(c.z1, p.z);
    }
    double size = std::max({ c.x1 - c.x0, c.y1 - c.y0, c.z1 - c.z0, 1e-9 });
    /* each edge, by its two points: how often it is used each way round */
    std::unordered_map<uint64_t, std::pair<int, int>> used;
    used.reserve(nt * 3);
    for (size_t t = 0; t < nt; t++)
        for (int k = 0; k < 3; k++) {
            uint64_t a = (uint32_t)tris[3 * t + k], b = (uint32_t)tris[3 * t + (k + 1) % 3];
            auto &u = used[a < b ? (a << 32 | b) : (b << 32 | a)];
            (a < b ? u.first : u.second)++;
        }
    for (auto &e : used) {
        int forward = e.second.first, back = e.second.second;
        if (forward + back == 1) c.open_edges++;
        else if (forward + back > 2) c.shared_edges++;
        else if (forward != 1) c.wrong_way++;
    }
    for (size_t t = 0; t < nt; t++) {
        V3 a = P(tris[3 * t]), b = P(tris[3 * t + 1]), d = P(tris[3 * t + 2]);
        V3 n = cross(sub(b, a), sub(d, a));
        if (sqrt(dot(n, n)) / 2 < 1e-12 * size * size) c.slivers++;
        c.volume += dot(a, cross(b, d)) / 6;
    }
    /* triangles passing through each other: only ones near each other are compared (a grid of cells) */
    {
        int cells = std::max(1, std::min(200, (int)cbrt((double)nt / 2)));
        double cell = size / cells * 1.0000001;
        std::unordered_map<uint64_t, std::vector<int>> grid;
        auto key = [&](int i, int j, int k) { return ((uint64_t)i << 42) | ((uint64_t)j << 21) | (uint64_t)k; };
        std::vector<std::array<int, 6>> spans(nt);
        for (size_t t = 0; t < nt; t++) {
            double lo[3] = { 1e300, 1e300, 1e300 }, hi[3] = { -1e300, -1e300, -1e300 };
            for (int k = 0; k < 3; k++) {
                V3 p = P(tris[3 * t + k]);
                double q[3] = { p.x - c.x0, p.y - c.y0, p.z - c.z0 };
                for (int d = 0; d < 3; d++) lo[d] = std::min(lo[d], q[d]), hi[d] = std::max(hi[d], q[d]);
            }
            for (int d = 0; d < 3; d++) {
                spans[t][d] = std::max(0, (int)floor(lo[d] / cell));
                spans[t][3 + d] = std::min(cells - 1, (int)floor(hi[d] / cell));
            }
            for (int i = spans[t][0]; i <= spans[t][3]; i++)
                for (int j = spans[t][1]; j <= spans[t][4]; j++)
                    for (int k = spans[t][2]; k <= spans[t][5]; k++) grid[key(i, j, k)].push_back((int)t);
        }
        double eps = 1e-9 * size;
        for (auto &g : grid) {
            std::vector<int> &here = g.second;
            for (size_t x = 0; x < here.size(); x++)
                for (size_t y = x + 1; y < here.size(); y++) {
                    int s = here[x], t = here[y];
                    bool neighbours = false;  /* (sharing a point: they meet there, as they should) */
                    for (int i = 0; i < 3 && !neighbours; i++)
                        for (int j = 0; j < 3; j++)
                            if (tris[3 * s + i] == tris[3 * t + j]) neighbours = true;
                    if (neighbours) continue;
                    /* compared once only: in the first cell both are in */
                    int first[3];
                    for (int d = 0; d < 3; d++) first[d] = std::max(spans[s][d], spans[t][d]);
                    if (key(first[0], first[1], first[2]) != g.first) continue;
                    V3 a[3] = { P(tris[3 * s]), P(tris[3 * s + 1]), P(tris[3 * s + 2]) };
                    V3 b[3] = { P(tris[3 * t]), P(tris[3 * t + 1]), P(tris[3 * t + 2]) };
                    if (cross_each_other(a, b, eps)) c.crossing++;
                }
        }
    }
    c.watertight = c.open_edges == 0 && c.shared_edges == 0 && c.wrong_way == 0;
    char said[160];
    if (c.open_edges) snprintf(said, sizeof said, "%lld edges have a triangle on one side only (there are holes in "
                               "the surface)", (long long)c.open_edges), add_problem(c, said);
    if (c.shared_edges) snprintf(said, sizeof said, "%lld edges are shared by more than two triangles",
                                 (long long)c.shared_edges), add_problem(c, said);
    if (c.wrong_way) snprintf(said, sizeof said, "%lld edges are between triangles facing opposite ways",
                              (long long)c.wrong_way), add_problem(c, said);
    if (c.watertight && c.volume <= 0) add_problem(c, "it is inside out (its triangles face inwards)");
    if (c.slivers) snprintf(said, sizeof said, "%lld triangles are squeezed to nothing", (long long)c.slivers),
                   add_problem(c, said);
    if (c.crossing) snprintf(said, sizeof said, "%lld pairs of triangles pass through each other",
                             (long long)c.crossing), add_problem(c, said);
    c.ready = c.problems.empty();
    if (c.problems.empty()) c.problems = "none";
    return c;
}

/* The print check record (pillar.py: PRINT_CHECK): watertight, ready, problems, triangles, volume, width, depth,
   height. */
struct CheckRecord {
    int64_t watertight, ready;
    char *problems;
    int64_t triangles;
    double volume, width, depth, height;
};

static void give_check(const Check &c, int64_t *answer, Alloc alloc) {
    CheckRecord *r = (CheckRecord *)made(sizeof *r, alloc);
    r->watertight = c.watertight;
    r->ready = c.ready;
    r->problems = copy_text(c.problems.c_str(), alloc);
    r->triangles = c.triangles;
    r->volume = c.volume;
    r->width = c.triangles ? c.x1 - c.x0 : 0;
    r->depth = c.triangles ? c.y1 - c.y0 : 0;
    r->height = c.triangles ? c.z1 - c.z0 : 0;
    *answer = (int64_t)(intptr_t)r;
}

/* values: the shape: the triangles it would be saved as, checked */
EXPORT int alk_dsg_check(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    const TopoDS_Shape &s = shape_at(values, 0);
    if (!is_solid(s)) stop("Only a solid shape can be printed; this one is flat (extrude it first).");
    Mesh m = mesh_of(s);
    give_check(check_mesh(m.xyz, m.tris), answer, alloc);
    END
}

/* --- files ---------------------------------------------------------------------------------------------------- */

static std::string extension(const char *path) {
    std::string p(path), e;
    size_t dot_at = p.find_last_of('.'), slash = p.find_last_of("/\\");
    if (dot_at == std::string::npos || (slash != std::string::npos && slash > dot_at)) return "";
    e = p.substr(dot_at + 1);
    for (char &ch : e) ch = (char)tolower((unsigned char)ch);
    return e;
}

static FILE *open_to_write(const char *path) {
    FILE *f = fopen(path, "wb");
    if (!f) stop("I couldn't write the file \"%s\": %s.", path, strerror(errno));
    return f;
}

/* Binary STL: an 80-byte header, the number of triangles, then each triangle's normal and corners (32-bit). */
static void write_stl(const char *path, const Mesh &m) {
    FILE *f = open_to_write(path);
    char header[80] = { 0 };
    snprintf(header, sizeof header, "Alankar (OpenCASCADE %s), millimetres", OCC_VERSION_COMPLETE);
    fwrite(header, 1, 80, f);
    uint32_t n = (uint32_t)(m.tris.size() / 3);
    fwrite(&n, 4, 1, f);
    for (size_t t = 0; t < n; t++) {
        V3 p[3];
        for (int k = 0; k < 3; k++) {
            int i = m.tris[3 * t + k];
            p[k] = { m.xyz[3 * i], m.xyz[3 * i + 1], m.xyz[3 * i + 2] };
        }
        V3 nn = cross(sub(p[1], p[0]), sub(p[2], p[0]));
        double l = sqrt(dot(nn, nn));
        float record[12] = { (float)(l ? nn.x / l : 0), (float)(l ? nn.y / l : 0), (float)(l ? nn.z / l : 0) };
        for (int k = 0; k < 3; k++)
            record[3 + 3 * k] = (float)p[k].x, record[4 + 3 * k] = (float)p[k].y, record[5 + 3 * k] = (float)p[k].z;
        uint16_t attributes = 0;
        fwrite(record, 4, 12, f);
        fwrite(&attributes, 2, 1, f);
    }
    if (fclose(f) != 0) stop("I couldn't finish writing \"%s\".", path);
}

/* A 3MF file is a zip with three parts in it; here they are stored as they are (no compression), each with its
   CRC-32 check, as the zip format says. */
static uint32_t crc32_of(const std::string &data) {
    static uint32_t table[256];
    if (!table[1])
        for (uint32_t i = 0; i < 256; i++) {
            uint32_t c = i;
            for (int k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320u ^ (c >> 1) : c >> 1;
            table[i] = c;
        }
    uint32_t c = 0xFFFFFFFFu;
    for (unsigned char ch : data) c = table[(c ^ ch) & 0xFF] ^ (c >> 8);
    return c ^ 0xFFFFFFFFu;
}

static void put16(std::string &out, uint16_t v) { out.append((const char *)&v, 2); }
static void put32(std::string &out, uint32_t v) { out.append((const char *)&v, 4); }

static void write_3mf(const char *path, const Mesh &m) {
    std::string model;
    model.reserve(m.xyz.size() * 12 + m.tris.size() * 12 + 1024);
    model += "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n"
             "<model unit=\"millimeter\" xml:lang=\"en-US\" "
             "xmlns=\"http://schemas.microsoft.com/3dmanufacturing/core/2015/02\">\n"
             " <metadata name=\"Application\">Alankar</metadata>\n"
             " <resources>\n  <object id=\"1\" type=\"model\">\n   <mesh>\n    <vertices>\n";
    char line[160];
    for (size_t i = 0; i < m.xyz.size() / 3; i++) {
        snprintf(line, sizeof line, "     <vertex x=\"%.9g\" y=\"%.9g\" z=\"%.9g\"/>\n", m.xyz[3 * i], m.xyz[3 * i + 1],
                 m.xyz[3 * i + 2]);
        model += line;
    }
    model += "    </vertices>\n    <triangles>\n";
    for (size_t t = 0; t < m.tris.size() / 3; t++) {
        snprintf(line, sizeof line, "     <triangle v1=\"%d\" v2=\"%d\" v3=\"%d\"/>\n", m.tris[3 * t], m.tris[3 * t + 1],
                 m.tris[3 * t + 2]);
        model += line;
    }
    model += "    </triangles>\n   </mesh>\n  </object>\n </resources>\n <build>\n  <item objectid=\"1\"/>\n"
             " </build>\n</model>\n";
    const std::pair<const char *, std::string> parts[] = {
        { "[Content_Types].xml",
          "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n"
          "<Types xmlns=\"http://schemas.openxmlformats.org/package/2006/content-types\">\n"
          " <Default Extension=\"rels\" ContentType=\"application/vnd.openxmlformats-package.relationships+xml\"/>\n"
          " <Default Extension=\"model\" ContentType=\"application/vnd.ms-package.3dmanufacturing-3dmodel+xml\"/>\n"
          "</Types>\n" },
        { "_rels/.rels",
          "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n"
          "<Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\">\n"
          " <Relationship Target=\"/3D/3dmodel.model\" Id=\"rel0\" "
          "Type=\"http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel\"/>\n"
          "</Relationships>\n" },
        { "3D/3dmodel.model", model },
    };
    std::string zip, directory;
    uint16_t entries = 0;
    for (const auto &part : parts) {
        uint32_t crc = crc32_of(part.second), size = (uint32_t)part.second.size(), at = (uint32_t)zip.size();
        uint16_t name_length = (uint16_t)strlen(part.first);
        put32(zip, 0x04034b50), put16(zip, 20), put16(zip, 0), put16(zip, 0), put16(zip, 0), put16(zip, 0x21);
        put32(zip, crc), put32(zip, size), put32(zip, size), put16(zip, name_length), put16(zip, 0);
        zip += part.first;
        zip += part.second;
        put32(directory, 0x02014b50), put16(directory, 20), put16(directory, 20), put16(directory, 0);
        put16(directory, 0), put16(directory, 0), put16(directory, 0x21), put32(directory, crc);
        put32(directory, size), put32(directory, size), put16(directory, name_length), put16(directory, 0);
        put16(directory, 0), put16(directory, 0), put16(directory, 0), put32(directory, 0), put32(directory, at);
        directory += part.first;
        entries++;
    }
    uint32_t directory_at = (uint32_t)zip.size();
    zip += directory;
    put32(zip, 0x06054b50), put16(zip, 0), put16(zip, 0), put16(zip, entries), put16(zip, entries);
    put32(zip, (uint32_t)directory.size()), put32(zip, directory_at), put16(zip, 0);
    FILE *f = open_to_write(path);
    fwrite(zip.data(), 1, zip.size(), f);
    if (fclose(f) != 0) stop("I couldn't finish writing \"%s\".", path);
}

static void write_step(const char *path, const TopoDS_Shape &s) {
    STEPControl_Writer writer;
    Interface_Static::SetCVal("write.step.unit", "MM");
    Interface_Static::SetCVal("write.step.product.name", "Alankar shape");
    if (writer.Transfer(s, STEPControl_AsIs) != IFSelect_RetDone) stop("I couldn't make this shape into STEP.");
    if (writer.Write(path) != IFSelect_RetDone) stop("I couldn't write the file \"%s\".", path);
}

/* values: the shape, the file's name: what is written is chosen by its ending (.stl, .3mf, .step or .stp) */
EXPORT int alk_dsg_save(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    const TopoDS_Shape &s = shape_at(values, 0);
    const char *path = (const char *)(intptr_t)values[1];
    std::string e = extension(path);
    if (e == "step" || e == "stp") {
        write_step(path, s);
    } else if (e == "stl" || e == "3mf") {
        if (!is_solid(s)) stop("Only a solid shape can be saved for printing; this one is flat (extrude it first).");
        Mesh m = mesh_of(s);
        if (e == "stl") write_stl(path, m);
        else write_3mf(path, m);
    } else {
        stop("A shape is saved as STL (\"part.stl\"), 3MF (\"part.3mf\") or STEP (\"part.step\"), but \"%s\" "
             "ends with none of these.", path);
    }
    *answer = 0;
    END
}

/* values: a STEP file's name: the shape in it (in millimetres, whatever units the file uses) */
EXPORT int alk_dsg_load(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    const char *path = (const char *)(intptr_t)values[0];
    std::string e = extension(path);
    if (e != "step" && e != "stp") stop("A shape is read from a STEP file (\"part.step\"), but \"%s\" isn't one.", path);
    FILE *f = fopen(path, "rb");
    if (!f) stop("I can't find the file \"%s\".", path);
    fclose(f);
    STEPControl_Reader reader;
    if (reader.ReadFile(path) != IFSelect_RetDone) stop("\"%s\" isn't a STEP file I can read.", path);
    if (reader.TransferRoots() == 0) stop("\"%s\" has no shape in it.", path);
    give(answer, reader.OneShape());
    END
}

/* Reading an STL file's triangles, binary or text; points are the same point when they are exactly equal (as
   they are in a closed STL file, which repeats each point in every triangle that uses it). */
static void read_stl(const char *path, std::vector<double> &xyz, std::vector<int> &tris) {
    FILE *f = fopen(path, "rb");
    if (!f) stop("I can't find the file \"%s\".", path);
    std::string data;
    char buffer[1 << 16];
    size_t got;
    while ((got = fread(buffer, 1, sizeof buffer, f)) > 0) data.append(buffer, got);
    fclose(f);
    std::unordered_map<std::string, int> seen;
    auto point = [&](float x, float y, float z) {
        char key[12];
        memcpy(key, &x, 4), memcpy(key + 4, &y, 4), memcpy(key + 8, &z, 4);
        auto found = seen.find(std::string(key, 12));
        if (found != seen.end()) return found->second;
        int i = (int)(xyz.size() / 3);
        xyz.push_back(x), xyz.push_back(y), xyz.push_back(z);
        seen.emplace(std::string(key, 12), i);
        return i;
    };
    bool binary = data.size() >= 84;
    if (binary) {
        uint32_t n;
        memcpy(&n, data.data() + 80, 4);
        binary = data.size() == 84 + (size_t)n * 50;
        if (binary)
            for (uint32_t t = 0; t < n; t++) {
                float v[12];
                memcpy(v, data.data() + 84 + (size_t)t * 50, 48);
                for (int k = 0; k < 3; k++) tris.push_back(point(v[3 + 3 * k], v[4 + 3 * k], v[5 + 3 * k]));
            }
    }
    if (!binary) {
        if (data.compare(0, 5, "solid") != 0) stop("\"%s\" isn't an STL file.", path);
        const char *at = data.c_str();
        float v[3];
        int corners = 0;
        while ((at = strstr(at, "vertex")) != NULL) {
            if (sscanf(at + 6, "%f %f %f", &v[0], &v[1], &v[2]) != 3) stop("\"%s\" has a corner I can't read.", path);
            tris.push_back(point(v[0], v[1], v[2]));
            corners++;
            at += 6;
        }
        if (corners % 3 != 0) stop("\"%s\" has a triangle without three corners.", path);
    }
}

/* values: an STL file's name: its triangles, checked for printing */
EXPORT int alk_dsg_check_file(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    const char *path = (const char *)(intptr_t)values[0];
    if (extension(path) != "stl") stop("A file is checked for printing when it is an STL file, but \"%s\" isn't.", path);
    std::vector<double> xyz;
    std::vector<int> tris;
    read_stl(path, xyz, tris);
    give_check(check_mesh(xyz, tris), answer, alloc);
    END
}

/* --- for the window ------------------------------------------------------------------------------------------- */

/* The shape's triangles for drawing: values: the shape. The answer is a block made with alloc: the number of
   triangles, then for each, its normal and three corners (12 floats). */
EXPORT int alk_dsg_triangles(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    Mesh m = mesh_of(shape_at(values, 0));
    size_t n = m.tris.size() / 3;
    char *block = (char *)alloc((int64_t)(8 + n * 48));
    int64_t count_of = (int64_t)n;
    memcpy(block, &count_of, 8);
    float *out = (float *)(block + 8);
    for (size_t t = 0; t < n; t++) {
        V3 p[3];
        for (int k = 0; k < 3; k++) {
            int i = m.tris[3 * t + k];
            p[k] = { m.xyz[3 * i], m.xyz[3 * i + 1], m.xyz[3 * i + 2] };
        }
        V3 nn = cross(sub(p[1], p[0]), sub(p[2], p[0]));
        double l = sqrt(dot(nn, nn));
        float *r = out + 12 * t;
        r[0] = (float)(l ? nn.x / l : 0), r[1] = (float)(l ? nn.y / l : 0), r[2] = (float)(l ? nn.z / l : 0);
        for (int k = 0; k < 3; k++) r[3 + 3 * k] = (float)p[k].x, r[4 + 3 * k] = (float)p[k].y, r[5 + 3 * k] = (float)p[k].z;
    }
    *answer = (int64_t)(intptr_t)block;
    END
}

/* Which OCCT this bridge was built with (for 'alankar doctor' and the tests). */
EXPORT const char *alk_dsg_version(void) { return OCC_VERSION_COMPLETE; }
