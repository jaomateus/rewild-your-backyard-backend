import graphene

from analysis.models import EnvironmentalData
from analysis.services import analyze_project
from projects.models import Project


class EnvironmentalDataType(graphene.ObjectType):
    climate_zone = graphene.String()
    soil_type = graphene.String()
    soil_ph = graphene.Float()
    rainfall_mm_year = graphene.Float()
    avg_temp = graphene.Float()
    slope = graphene.Float()
    sun_exposure = graphene.String()


class AnalyzeProject(graphene.Mutation):
    class Arguments:
        project_id = graphene.ID(required=True)

    Output = EnvironmentalDataType

    def mutate(self, info, project_id):
        user_id = info.context.user_id
        if not user_id:
            raise Exception("Authentication required")
        project = Project.objects.get(id=project_id, user_id=user_id)
        return analyze_project(project)


class Mutation(graphene.ObjectType):
    analyze_project = AnalyzeProject.Field()
