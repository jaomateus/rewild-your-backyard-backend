import graphene
from graphql.language.ast import (
    StringValueNode, IntValueNode, FloatValueNode,
    BooleanValueNode, ListValueNode, ObjectValueNode,
    NullValueNode,
)

from projects.models import Project
from projects.services import create_project, save_polygon
from analysis.schema import EnvironmentalDataType
from recommendations.schema import RecommendationType


class JSON(graphene.Scalar):
    """Arbitrary JSON scalar for GeoJSON payloads."""

    @staticmethod
    def serialize(val):
        return val

    @staticmethod
    def parse_value(val):
        return val

    @staticmethod
    def parse_literal(node, _variables=None):
        if isinstance(node, StringValueNode):
            return node.value
        if isinstance(node, IntValueNode):
            return int(node.value)
        if isinstance(node, FloatValueNode):
            return float(node.value)
        if isinstance(node, BooleanValueNode):
            return node.value
        if isinstance(node, NullValueNode):
            return None
        if isinstance(node, ListValueNode):
            return [JSON.parse_literal(v) for v in node.values]
        if isinstance(node, ObjectValueNode):
            return {f.name.value: JSON.parse_literal(f.value) for f in node.fields}
        return None


class ProjectType(graphene.ObjectType):
    id = graphene.ID()
    name = graphene.String()
    polygon = JSON()
    area_m2 = graphene.Float()
    created_at = graphene.DateTime()
    environmental_data = graphene.Field(EnvironmentalDataType)
    recommendations = graphene.List(RecommendationType)

    def resolve_recommendations(self, info):
        return self.recommendations.select_related("plant").all()

    def resolve_polygon(self, info):
        if self.polygon:
            import json
            return json.loads(self.polygon.geojson)
        return None

    def resolve_environmental_data(self, info):
        try:
            return self.environmental_data
        except Exception:
            return None


class Query(graphene.ObjectType):
    projects = graphene.List(ProjectType)
    project = graphene.Field(ProjectType, id=graphene.ID(required=True))

    def resolve_projects(self, info):
        user_id = info.context.user_id
        if not user_id:
            raise Exception("Authentication required")
        return Project.objects.filter(user_id=user_id).order_by("-created_at")

    def resolve_project(self, info, id):
        user_id = info.context.user_id
        if not user_id:
            raise Exception("Authentication required")
        return Project.objects.get(id=id, user_id=user_id)


class CreateProject(graphene.Mutation):
    class Arguments:
        name = graphene.String(required=True)

    id = graphene.ID()
    name = graphene.String()

    def mutate(self, info, name):
        user_id = info.context.user_id
        if not user_id:
            raise Exception("Authentication required")
        project = create_project(user_id, name)
        return CreateProject(id=project.id, name=project.name)


class SavePolygon(graphene.Mutation):
    class Arguments:
        project_id = graphene.ID(required=True)
        geojson = JSON(required=True)

    id = graphene.ID()
    area_m2 = graphene.Float()

    def mutate(self, info, project_id, geojson):
        user_id = info.context.user_id
        if not user_id:
            raise Exception("Authentication required")
        project = Project.objects.get(id=project_id, user_id=user_id)
        project = save_polygon(project, geojson)
        return SavePolygon(id=project.id, area_m2=project.area_m2)


class Mutation(graphene.ObjectType):
    create_project = CreateProject.Field()
    save_polygon = SavePolygon.Field()
