import graphene

from projects.models import Project
from recommendations.services import recommend_plants


class PlantType(graphene.ObjectType):
    id = graphene.ID()
    name = graphene.String()
    common_name = graphene.String()
    image_url = graphene.String()
    description = graphene.String()
    water_needs = graphene.String()
    layer = graphene.String()


class RecommendationType(graphene.ObjectType):
    id = graphene.ID()
    plant = graphene.Field(PlantType)
    score = graphene.Float()
    reason = graphene.String()


class RecommendPlants(graphene.Mutation):
    class Arguments:
        project_id = graphene.ID(required=True)

    Output = graphene.List(RecommendationType)

    def mutate(self, info, project_id):
        user_id = info.context.user_id
        if not user_id:
            raise Exception("Authentication required")
        project = Project.objects.get(id=project_id, user_id=user_id)
        if not hasattr(project, "environmental_data"):
            raise Exception("Run environmental analysis first")
        return recommend_plants(project)


class Mutation(graphene.ObjectType):
    recommend_plants = RecommendPlants.Field()
