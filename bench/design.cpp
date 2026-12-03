// The design speed test in C++ (alankar bench --design): the same three models as design.alk, made with
// OpenCASCADE 8.0.2 directly, the same build of it, with the same operations and settings as Alankar's bridge
// (alankar/bridges/design/design_bridge.cpp):
//   1. the shelf bracket (examples/bracket): two plates joined, upright corners rounded, two braces, four holes
//   2. the wing section (examples/wing): a loft from a NACA 2412 aerofoil to a smaller one
//   3. a 100 by 100 mm plate with 100 holes, made as one cut of all of them
// Each is measured (its volume) and saved: STL, meshed to 0.01 mm and 0.2 radians, and STEP. The volumes printed
// must be Alankar's: the same models.
//
// Written as a C++ programmer would use OpenCASCADE: OCCT's own STL writer (StlAPI_Writer) and no checks beyond
// OCCT's own (Alankar's bridge also checks each cut takes something away, each rounding leaves a valid solid, ...).

#include <BRepAlgoAPI_Cut.hxx>
#include <BRepAlgoAPI_Fuse.hxx>
#include <BRepAdaptor_Curve.hxx>
#include <BRepBuilderAPI_MakeEdge.hxx>
#include <BRepBuilderAPI_MakeFace.hxx>
#include <BRepBuilderAPI_MakeWire.hxx>
#include <BRepBuilderAPI_Transform.hxx>
#include <BRepFilletAPI_MakeFillet.hxx>
#include <BRepGProp.hxx>
#include <BRepMesh_IncrementalMesh.hxx>
#include <BRepOffsetAPI_ThruSections.hxx>
#include <BRepPrimAPI_MakeBox.hxx>
#include <BRepPrimAPI_MakeCylinder.hxx>
#include <BRepTools.hxx>
#include <BRep_Tool.hxx>
#include <GProp_GProps.hxx>
#include <GeomAPI_Interpolate.hxx>
#include <Interface_Static.hxx>
#include <Message.hxx>
#include <Message_Messenger.hxx>
#include <Message_PrinterOStream.hxx>
#include <NCollection_HArray1.hxx>
#include <NCollection_IndexedDataMap.hxx>
#include <NCollection_List.hxx>
#include <STEPControl_Writer.hxx>
#include <ShapeUpgrade_UnifySameDomain.hxx>
#include <StlAPI_Writer.hxx>
#include <TopExp.hxx>
#include <TopExp_Explorer.hxx>
#include <TopTools_ShapeMapHasher.hxx>
#include <TopoDS.hxx>
#include <gp_Ax1.hxx>
#include <gp_Ax2.hxx>
#include <gp_Trsf.hxx>

#include <cmath>
#include <cstdio>
#include <vector>

static const double PI = 3.14159265358979323846;
static const double LINEAR = 0.01, ANGULAR = 0.2;

static TopoDS_Shape tidy(const TopoDS_Shape &s) {
    ShapeUpgrade_UnifySameDomain unify(s, Standard_True, Standard_True, Standard_False);
    unify.Build();
    return unify.Shape();
}

static TopoDS_Shape join(const TopoDS_Shape &a, const NCollection_List<TopoDS_Shape> &tools) {
    NCollection_List<TopoDS_Shape> first;
    first.Append(a);
    BRepAlgoAPI_Fuse fuse;
    fuse.SetArguments(first);
    fuse.SetTools(tools);
    fuse.SetRunParallel(Standard_True);
    fuse.Build();
    return tidy(fuse.Shape());
}

static TopoDS_Shape join(const TopoDS_Shape &a, const TopoDS_Shape &b) {
    NCollection_List<TopoDS_Shape> tools;
    tools.Append(b);
    return join(a, tools);
}

static TopoDS_Shape cut(const TopoDS_Shape &a, const TopoDS_Shape &b) {
    NCollection_List<TopoDS_Shape> first, second;
    first.Append(a);
    second.Append(b);
    BRepAlgoAPI_Cut op;
    op.SetArguments(first);
    op.SetTools(second);
    op.SetRunParallel(Standard_True);
    op.Build();
    return tidy(op.Shape());
}

static TopoDS_Shape box(double w, double d, double h) {
    return BRepPrimAPI_MakeBox(gp_Pnt(-w / 2, -d / 2, 0), w, d, h).Shape();
}

static TopoDS_Shape transformed(const TopoDS_Shape &s, const gp_Trsf &t) {
    return BRepBuilderAPI_Transform(s, t, Standard_True).Shape();
}

static TopoDS_Shape moved(const TopoDS_Shape &s, double x, double y, double z) {
    gp_Trsf t;
    t.SetTranslation(gp_Vec(x, y, z));
    return transformed(s, t);
}

static TopoDS_Shape repeated(const TopoDS_Shape &s, int n, double gap, const gp_Vec &along) {
    NCollection_List<TopoDS_Shape> rest;
    for (int i = 1; i < n; i++) rest.Append(moved(s, along.X() * gap * i, along.Y() * gap * i, along.Z() * gap * i));
    return join(s, rest);
}

/* a hole all the way through: a cylinder from outside to outside, cut away */
static TopoDS_Shape drilled(const TopoDS_Shape &s, double r, const gp_Pnt &from, const gp_Dir &into, double length) {
    return cut(s, BRepPrimAPI_MakeCylinder(gp_Ax2(from, into), r, length).Shape());
}

/* every straight upright edge where two faces meet at an angle, rounded */
static TopoDS_Shape round_upright(const TopoDS_Shape &s, double r) {
    NCollection_IndexedDataMap<TopoDS_Shape, NCollection_List<TopoDS_Shape>, TopTools_ShapeMapHasher> faces_of;
    TopExp::MapShapesAndAncestors(s, TopAbs_EDGE, TopAbs_FACE, faces_of);
    BRepFilletAPI_MakeFillet fillet(s);
    for (int i = 1; i <= faces_of.Extent(); i++) {
        TopoDS_Edge e = TopoDS::Edge(faces_of.FindKey(i));
        const NCollection_List<TopoDS_Shape> &faces = faces_of(i);
        if (BRep_Tool::Degenerated(e) || faces.Extent() != 2) continue;
        TopoDS_Face f1 = TopoDS::Face(faces.First()), f2 = TopoDS::Face(faces.Last());
        if (f1.IsSame(f2) || BRep_Tool::Continuity(e, f1, f2) >= GeomAbs_G1) continue;
        BRepAdaptor_Curve c(e);
        if (c.GetType() == GeomAbs_Line && std::fabs(std::fabs(c.Line().Direction().Z()) - 1) < 1e-9)
            fillet.Add(r, e);
    }
    fillet.Build();
    return tidy(fillet.Shape());
}

/* NACA four-digit aerofoil (NACA Report 460): the outline through 241 points, closed by the trailing edge, in the
   x-z plane, facing +y */
static TopoDS_Shape aerofoil(int code, double chord) {
    double m = (code / 1000) / 100.0, p = (code / 100 % 10) / 10.0, t = (code % 100) / 100.0;
    const int N = 120;
    std::vector<double> ux, uz, lx, lz;
    for (int i = 0; i <= N; i++) {
        double xc = 0.5 * (1 - std::cos(PI * i / N));
        double yt = 5 * t * (0.2969 * std::sqrt(xc) - 0.1260 * xc - 0.3516 * xc * xc + 0.2843 * xc * xc * xc
                             - 0.1015 * xc * xc * xc * xc);
        double yc = 0, slope = 0;
        if (m > 0) {
            if (xc < p) yc = m / (p * p) * (2 * p * xc - xc * xc), slope = 2 * m / (p * p) * (p - xc);
            else yc = m / ((1 - p) * (1 - p)) * ((1 - 2 * p) + 2 * p * xc - xc * xc),
                 slope = 2 * m / ((1 - p) * (1 - p)) * (p - xc);
        }
        double theta = std::atan(slope);
        ux.push_back(chord * (xc - yt * std::sin(theta))), uz.push_back(chord * (yc + yt * std::cos(theta)));
        lx.push_back(chord * (xc + yt * std::sin(theta))), lz.push_back(chord * (yc - yt * std::cos(theta)));
    }
    std::vector<gp_Pnt> points;
    for (int i = N; i >= 0; i--) points.push_back(gp_Pnt(ux[i], 0, uz[i]));
    for (int i = 1; i <= N; i++) points.push_back(gp_Pnt(lx[i], 0, lz[i]));
    occ::handle<NCollection_HArray1<gp_Pnt>> array = new NCollection_HArray1<gp_Pnt>(1, (int)points.size());
    for (size_t i = 0; i < points.size(); i++) array->SetValue((int)i + 1, points[i]);
    GeomAPI_Interpolate curve(array, Standard_False, 1e-9);
    curve.Perform();
    BRepBuilderAPI_MakeWire wire;
    wire.Add(BRepBuilderAPI_MakeEdge(curve.Curve()).Edge());
    wire.Add(BRepBuilderAPI_MakeEdge(points.back(), points.front()).Edge());
    return BRepBuilderAPI_MakeFace(wire.Wire(), Standard_True).Face();
}

static TopoDS_Shape loft(const TopoDS_Shape &root, const TopoDS_Shape &tip) {
    BRepOffsetAPI_ThruSections sections(Standard_True, Standard_False, 1e-6);
    sections.AddWire(BRepTools::OuterWire(TopoDS::Face(root)));
    sections.AddWire(BRepTools::OuterWire(TopoDS::Face(tip)));
    sections.CheckCompatibility(Standard_True);
    sections.Build();
    return sections.Shape();
}

static double volume(const TopoDS_Shape &s) {
    GProp_GProps props;
    BRepGProp::VolumeProperties(s, props, 1e-10);
    return props.Mass();
}

static void save(const TopoDS_Shape &s, const char *stl, const char *step) {
    BRepMesh_IncrementalMesh(s, LINEAR, Standard_False, ANGULAR, Standard_True);
    StlAPI_Writer writer;
    writer.ASCIIMode() = Standard_False;  // (binary, as Alankar writes: OCCT's default is text, 5 times bigger)
    writer.Write(s, stl);
    if (step) {
        STEPControl_Writer w;
        Interface_Static::SetCVal("write.step.unit", "MM");
        w.Transfer(s, STEPControl_AsIs);
        w.Write(step);
    }
}

int main() {
    Message::DefaultMessenger()->RemovePrinters(STANDARD_TYPE(Message_PrinterOStream));  // (the STEP writer's chatter)

    // 1. the bracket
    TopoDS_Shape bracket = join(box(60, 40, 5), moved(box(60, 5, 40), 0, -17.5, 0));
    bracket = round_upright(bracket, 2);
    gp_Trsf turn;
    turn.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(0, 1, 0)), 90 * PI / 180);
    TopoDS_Shape curve = transformed(BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), 10, 7).Shape(),
                                     turn);
    TopoDS_Shape brace = cut(moved(box(5, 12, 12), 2.5, -9, 5), moved(curve, -1, -3, 17));
    bracket = join(bracket, repeated(moved(brace, -27.5, 0, 0), 2, 50, gp_Vec(1, 0, 0)));
    for (double x : {-15.0, 15.0}) bracket = drilled(bracket, 2.5, gp_Pnt(x, 5, 41.6), gp_Dir(0, 0, -1), 43.2);
    for (double x : {-15.0, 15.0}) bracket = drilled(bracket, 2.5, gp_Pnt(x, -21.6, 28), gp_Dir(0, 1, 0), 43.2);
    std::printf("%.15g\n", volume(bracket));
    save(bracket, "bracket_cpp.stl", "bracket_cpp.step");

    // 2. the wing
    TopoDS_Shape root = aerofoil(2412, 200), tip = moved(aerofoil(2412, 120), 40, 600, 0);
    TopoDS_Shape wing = loft(root, tip);
    std::printf("%.15g\n", volume(wing));
    save(wing, "wing_cpp.stl", "wing_cpp.step");

    // 3. the plate with 100 holes
    TopoDS_Shape pin = moved(BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), 1.5, 7).Shape(),
                             -40.5, -40.5, -1);
    TopoDS_Shape pins = repeated(repeated(pin, 10, 9, gp_Vec(1, 0, 0)), 10, 9, gp_Vec(0, 1, 0));
    TopoDS_Shape plate = cut(box(100, 100, 5), pins);
    std::printf("%.15g\n", volume(plate));
    save(plate, "plate_cpp.stl", nullptr);
    return 0;
}
